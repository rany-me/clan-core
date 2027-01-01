package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"testing"
)

func command(t *testing.T, stdin, name string, args ...string) string {
	t.Helper()
	cmd := exec.Command(name, args...)
	cmd.Stdin = strings.NewReader(stdin)
	out, err := cmd.Output()
	if err != nil {
		t.Fatalf("%s: %s", name, err)
	}
	return string(out)
}

type machine struct {
	t   *testing.T
	dir string
	key string
}

func newMachine(t *testing.T) *machine {
	dir := t.TempDir()
	m := &machine{t: t, dir: dir, key: filepath.Join(dir, "key")}
	command(t, "", "age-keygen", "-o", m.key)
	if err := os.Mkdir(filepath.Join(dir, "secrets.d"), 0o751); err != nil {
		t.Fatal(err)
	}
	return m
}

func (m *machine) secret(name, value string, units ...string) secret {
	m.t.Helper()
	recipient := strings.TrimSpace(command(m.t, "", "age-keygen", "-y", m.key))
	source := filepath.Join(m.t.TempDir(), "secret")
	command(m.t, value, "age", "-r", recipient, "-o", source)
	return secret{
		file: file{
			Name: name, Path: filepath.Join(m.dir, "secrets", name),
			Mode: "0440", RestartUnits: units,
		},
		Source: source, Placeholder: "<" + name + ">",
	}
}

func (m *machine) manifest(secrets []secret, templates ...template) *manifest {
	return &manifest{
		Mountpoint: filepath.Join(m.dir, "secrets.d"),
		Symlink:    filepath.Join(m.dir, "secrets"),
		Identities: []string{filepath.Join(m.dir, "missing"), m.key},
		Secrets:    secrets, Templates: templates,
	}
}

func (m *machine) install(man *manifest) {
	m.t.Helper()
	if err := install(man, options{ignorePasswd: true, dry: false}); err != nil {
		m.t.Fatal(err)
	}
}

func (m *machine) expect(path, want string) {
	m.t.Helper()
	got, err := os.ReadFile(filepath.Join(m.dir, path))
	if err != nil {
		m.t.Fatal(err)
	}
	if string(got) != want {
		m.t.Errorf("%s: got %q, want %q", path, got, want)
	}
}

func TestInstall(t *testing.T) {
	m := newMachine(t)
	binary := "\x00\xff\n"
	m.install(m.manifest(
		[]secret{
			m.secret("vars/a/binary", binary),
			// Looks like the placeholder of another secret
			m.secret("vars/a/tricky", "<vars/a/binary>"),
		},
		template{
			file:    file{Name: "app/env", Path: filepath.Join(m.dir, "elsewhere/env"), Mode: "0400"},
			Content: "A=<vars/a/tricky>\n",
		},
	))
	m.expect("secrets/vars/a/binary", binary)
	m.expect("secrets/rendered/app/env", "A=<vars/a/binary>\n")
	m.expect("elsewhere/env", "A=<vars/a/binary>\n")

	info, err := os.Stat(filepath.Join(m.dir, "secrets/vars/a/binary"))
	if err != nil {
		t.Fatal(err)
	}
	if info.Mode().Perm() != 0o440 {
		t.Errorf("mode is %o", info.Mode().Perm())
	}
}

func TestGenerations(t *testing.T) {
	m := newMachine(t)
	// As sops-nix leaves it, which used the same directories
	if err := os.MkdirAll(filepath.Join(m.dir, "secrets.d/7/vars"), 0o751); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(m.dir, "secrets.d/7/vars/same"), []byte("1"), 0o400); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(filepath.Join(m.dir, "secrets.d/7"), filepath.Join(m.dir, "secrets")); err != nil {
		t.Fatal(err)
	}

	m.install(m.manifest([]secret{m.secret("vars/same", "1"), m.secret("vars/new", "2")}))
	m.expect("secrets.d/8/vars/new", "2")
	if _, err := os.Stat(filepath.Join(m.dir, "secrets.d/7")); !os.IsNotExist(err) {
		t.Errorf("the old generation is still there: %v", err)
	}

	// A secret that cannot be decrypted leaves the others as they are
	bad := m.secret("vars/new", "3")
	if err := os.WriteFile(bad.Source, []byte("garbage"), 0o600); err != nil {
		t.Fatal(err)
	}
	err := install(m.manifest([]secret{m.secret("vars/same", "changed"), bad}), options{ignorePasswd: true})
	if err == nil || !strings.Contains(err.Error(), "vars/new") {
		t.Errorf("unexpected error %v", err)
	}
	m.expect("secrets/vars/same", "1")
}

func TestUnitsToRestart(t *testing.T) {
	m := newMachine(t)
	units := func(man *manifest) []string {
		t.Helper()
		if err := man.decrypt(); err != nil {
			t.Fatal(err)
		}
		got, err := man.unitsToRestart()
		if err != nil {
			t.Fatal(err)
		}
		return got
	}
	first := []secret{m.secret("same", "1", "same.service"), m.secret("changed", "1", "changed.service")}
	if got := units(m.manifest(first)); got != nil {
		t.Errorf("restarts %v at boot", got)
	}
	m.install(m.manifest(first))

	got := units(m.manifest([]secret{
		first[0],
		m.secret("changed", "2", "changed.service", "both.service"),
		m.secret("new", "3", "new.service", "both.service"),
	}))
	if want := []string{"changed.service", "both.service", "new.service"}; !slices.Equal(got, want) {
		t.Errorf("got %v, want %v", got, want)
	}
}

func TestNoKey(t *testing.T) {
	m := newMachine(t)
	man := m.manifest([]secret{m.secret("a", "1")})
	man.Identities = man.Identities[:1]
	if err := install(man, options{ignorePasswd: true}); err == nil || !strings.Contains(err.Error(), "none of the keys") {
		t.Errorf("unexpected error %v", err)
	}
}
