// sept-install-secrets decrypts the secret vars of a machine into a ramfs,
// renders the templates that contain them, and restarts the units that use
// what changed.
//
// Every run writes a new generation and then switches a symlink to it, so a
// failure leaves the previous secrets in place.
package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"os"
	"os/exec"
	"os/user"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
)

// Keep in sync with secrets.nix
const renderedDir = "rendered"

// file is what secrets and templates have in common.
type file struct {
	// Relative to the directory of the generation
	Name         string   `json:"name"`
	Path         string   `json:"path"`
	Mode         string   `json:"mode"`
	Owner        string   `json:"owner"`
	Group        string   `json:"group"`
	RestartUnits []string `json:"restartUnits"`

	mode     os.FileMode
	uid, gid int
	value    []byte
}

type secret struct {
	file
	// The encrypted file
	Source      string `json:"source"`
	Placeholder string `json:"placeholder"`
}

type template struct {
	file
	Content string `json:"content"`
}

type manifest struct {
	// Where the generations are, e.g. /run/secrets.d
	Mountpoint string `json:"mountpoint"`
	// The symlink to the current one, e.g. /run/secrets
	Symlink    string     `json:"symlink"`
	Identities []string   `json:"identities"`
	Secrets    []secret   `json:"secrets"`
	Templates  []template `json:"templates"`
}

type options struct {
	// Before users exist, everything belongs to root
	ignorePasswd bool
	// Only report what would restart
	dry bool
	// Restart with systemctl instead of through switch-to-configuration
	systemctl bool
}

func readManifest(path string) (*manifest, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var m manifest
	if err := json.Unmarshal(data, &m); err != nil {
		return nil, fmt.Errorf("parse %s: %w", path, err)
	}
	return &m, nil
}

// files returns all files to install, secrets first.
func (m *manifest) files() []*file {
	var files []*file
	for i := range m.Secrets {
		files = append(files, &m.Secrets[i].file)
	}
	for i := range m.Templates {
		files = append(files, &m.Templates[i].file)
	}
	return files
}

// lookupID takes a name or a number, as the options of Sept do.
func lookupID(name string, lookup func(string) (string, error)) (int, error) {
	if id, err := strconv.ParseUint(name, 10, 32); err == nil {
		return int(id), nil
	}
	id, err := lookup(name)
	if err != nil {
		return 0, err
	}
	return strconv.Atoi(id)
}

func lookupUser(name string) (string, error) {
	u, err := user.Lookup(name)
	if err != nil {
		return "", err
	}
	return u.Uid, nil
}

func lookupGroup(name string) (string, error) {
	g, err := user.LookupGroup(name)
	if err != nil {
		return "", err
	}
	return g.Gid, nil
}

func (f *file) resolve(ignorePasswd bool) error {
	mode, err := strconv.ParseUint(f.Mode, 8, 12)
	if err != nil {
		return fmt.Errorf("mode of %s: %w", f.Name, err)
	}
	f.mode = os.FileMode(mode)
	if ignorePasswd {
		return nil
	}
	if f.uid, err = lookupID(f.Owner, lookupUser); err != nil {
		return fmt.Errorf("owner of %s: %w", f.Name, err)
	}
	if f.gid, err = lookupID(f.Group, lookupGroup); err != nil {
		return fmt.Errorf("group of %s: %w", f.Name, err)
	}
	return nil
}

func (m *manifest) decrypt() error {
	args := []string{"--decrypt"}
	for _, path := range m.Identities {
		// One of several keys is enough
		if _, err := os.Stat(path); err != nil {
			fmt.Fprintf(os.Stderr, "skipping key: %s\n", err)
			continue
		}
		args = append(args, "--identity", path)
	}
	if len(args) == 1 {
		return fmt.Errorf("none of the keys to decrypt with exist: %q", m.Identities)
	}
	for i := range m.Secrets {
		s := &m.Secrets[i]
		var stdout, stderr bytes.Buffer
		cmd := exec.Command("age", append(args[:len(args):len(args)], s.Source)...)
		cmd.Stdout = &stdout
		cmd.Stderr = &stderr
		if err := cmd.Run(); err != nil {
			return fmt.Errorf("decrypt %s: %w\n%s", s.Name, err, stderr.String())
		}
		s.value = stdout.Bytes()
	}
	return nil
}

func (m *manifest) render() {
	var pairs []string
	for _, s := range m.Secrets {
		pairs = append(pairs, s.Placeholder, string(s.value))
	}
	// Goes over the text once, so what a secret contains is never replaced
	replacer := strings.NewReplacer(pairs...)
	for i := range m.Templates {
		t := &m.Templates[i]
		t.value = []byte(replacer.Replace(t.Content))
	}
}

// nextGeneration returns the number after the one the symlink points to.
func (m *manifest) nextGeneration() (int, error) {
	target, err := os.Readlink(m.Symlink)
	if errors.Is(err, os.ErrNotExist) {
		return 1, nil
	}
	if err != nil {
		return 0, err
	}
	if filepath.Dir(target) != m.Mountpoint {
		return 1, nil
	}
	current, err := strconv.Atoi(filepath.Base(target))
	if err != nil {
		return 0, fmt.Errorf("%s points to %s, which is not a generation", m.Symlink, target)
	}
	return current + 1, nil
}

func (f *file) write(generation string) error {
	path := filepath.Join(generation, f.Name)
	// Others may pass through the directories, but not list them
	if err := os.MkdirAll(filepath.Dir(path), 0o751); err != nil {
		return err
	}
	// Not readable by anyone else until it has its owner
	if err := os.WriteFile(path, f.value, 0o600); err != nil {
		return err
	}
	if os.Geteuid() == 0 {
		if err := os.Chown(path, f.uid, f.gid); err != nil {
			return err
		}
	}
	return os.Chmod(path, f.mode)
}

func replaceSymlink(target, path string) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	dir, err := os.MkdirTemp(filepath.Dir(path), ".sept-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	tmp := filepath.Join(dir, "link")
	if err := os.Symlink(target, tmp); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}

// unitsToRestart compares the files with the current generation.
func (m *manifest) unitsToRestart() ([]string, error) {
	// At boot no unit has started with older secrets
	if _, err := os.Stat(m.Symlink); errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	var units []string
	seen := map[string]bool{}
	for _, f := range m.files() {
		old, err := os.ReadFile(filepath.Join(m.Symlink, f.Name))
		switch {
		case err == nil && bytes.Equal(old, f.value):
			continue
		case err == nil,
			errors.Is(err, os.ErrNotExist),
			errors.Is(err, syscall.ENOTDIR),
			errors.Is(err, syscall.EISDIR):
		default:
			return nil, err
		}
		for _, unit := range f.RestartUnits {
			if !seen[unit] {
				seen[unit] = true
				units = append(units, unit)
			}
		}
	}
	return units, nil
}

func restart(units []string, opts options) error {
	if len(units) == 0 {
		return nil
	}
	if opts.systemctl {
		if opts.dry {
			fmt.Fprintf(os.Stderr, "would restart %s\n", strings.Join(units, ", "))
			return nil
		}
		// The units are ordered after this one, so waiting would deadlock
		cmd := exec.Command("systemctl", append([]string{"--no-block", "try-restart"}, units...)...)
		cmd.Stdout = os.Stderr
		cmd.Stderr = os.Stderr
		return cmd.Run()
	}
	list := "/run/nixos/activation-restart-list"
	if opts.dry {
		list = "/run/nixos/dry-activation-restart-list"
	}
	f, err := os.OpenFile(list, os.O_APPEND|os.O_WRONLY|os.O_CREATE, 0o600)
	if errors.Is(err, os.ErrNotExist) {
		return nil // not run by switch-to-configuration
	}
	if err != nil {
		return err
	}
	_, err = f.WriteString(strings.Join(units, "\n") + "\n")
	return errors.Join(err, f.Close())
}

func (m *manifest) prune(current string) error {
	entries, err := os.ReadDir(m.Mountpoint)
	if err != nil {
		return err
	}
	for _, entry := range entries {
		if _, err := strconv.Atoi(entry.Name()); err != nil || entry.Name() == current {
			continue
		}
		if err := os.RemoveAll(filepath.Join(m.Mountpoint, entry.Name())); err != nil {
			return err
		}
	}
	return nil
}

func install(m *manifest, opts options) error {
	for i := range m.Templates {
		t := &m.Templates[i]
		t.Name = filepath.Join(renderedDir, t.Name)
	}
	for _, f := range m.files() {
		// Users that the new configuration adds do not exist in a dry run
		if err := f.resolve(opts.ignorePasswd || opts.dry); err != nil {
			return err
		}
	}
	if err := m.decrypt(); err != nil {
		return err
	}
	m.render()

	units, err := m.unitsToRestart()
	if err != nil {
		return err
	}
	if opts.dry {
		return restart(units, opts)
	}

	number, err := m.nextGeneration()
	if err != nil {
		return err
	}
	current := strconv.Itoa(number)
	generation := filepath.Join(m.Mountpoint, current)
	// What an interrupted run left
	if err := os.RemoveAll(generation); err != nil {
		return err
	}
	if err := os.Mkdir(generation, 0o751); err != nil {
		return err
	}
	for _, f := range m.files() {
		if err := f.write(generation); err != nil {
			return err
		}
	}
	if err := replaceSymlink(generation, m.Symlink); err != nil {
		return err
	}
	for _, f := range m.files() {
		target := filepath.Join(m.Symlink, f.Name)
		if target == f.Path {
			continue
		}
		if err := replaceSymlink(target, f.Path); err != nil {
			return err
		}
	}
	// Only now, as a unit may start right away
	if err := restart(units, opts); err != nil {
		return err
	}
	return m.prune(current)
}

func run() error {
	opts := options{dry: os.Getenv("NIXOS_ACTION") == "dry-activate"}
	flag.BoolVar(&opts.ignorePasswd, "ignore-passwd", false, "give everything to root")
	flag.BoolVar(&opts.systemctl, "systemctl", false, "restart units with systemctl")
	flag.Parse()
	if flag.NArg() != 1 {
		return errors.New("usage: sept-install-secrets [OPTION] MANIFEST")
	}
	m, err := readManifest(flag.Arg(0))
	if err != nil {
		return err
	}
	if !opts.dry {
		if err := mountSecretFs(m.Mountpoint); err != nil {
			return err
		}
	}
	return install(m, opts)
}

func main() {
	// Modes are set exactly
	syscall.Umask(0)
	if err := run(); err != nil {
		fmt.Fprintf(os.Stderr, "sept-install-secrets: %s\n", err)
		os.Exit(1)
	}
}
