package main

import (
	"fmt"
	"os"
	"syscall"
)

const ramfsMagic = 0x858458f6

// mountSecretFs mounts a ramfs, which unlike a tmpfs is never swapped out.
func mountSecretFs(dir string) error {
	if err := os.MkdirAll(dir, 0o751); err != nil {
		return err
	}
	var stat syscall.Statfs_t
	if err := syscall.Statfs(dir, &stat); err != nil {
		return fmt.Errorf("statfs %s: %w", dir, err)
	}
	if uint32(stat.Type) == ramfsMagic {
		return nil
	}
	flags := uintptr(syscall.MS_NODEV | syscall.MS_NOSUID | syscall.MS_NOEXEC)
	if err := syscall.Mount("none", dir, "ramfs", flags, "mode=0751"); err != nil {
		return fmt.Errorf("mount ramfs on %s: %w", dir, err)
	}
	return nil
}
