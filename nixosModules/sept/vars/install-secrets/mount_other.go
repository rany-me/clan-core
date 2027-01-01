//go:build !linux

package main

import "errors"

func mountSecretFs(string) error {
	return errors.New("secrets can only be installed on Linux")
}
