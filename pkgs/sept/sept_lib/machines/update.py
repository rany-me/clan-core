import json
import logging
import os
import re
import shlex
import uuid
from contextlib import ExitStack
from typing import TYPE_CHECKING, Any, Literal, cast

from sept_cli.hyperlink import hyperlink_same_text_and_url
from sept_cli.vars.upload import upload_secret_vars

from sept_lib.async_run import is_async_cancelled
from sept_lib.cmd import Log, MsgColor, RunOpts, run
from sept_lib.colors import AnsiColor
from sept_lib.docs import guides_url
from sept_lib.errors import SeptCmdError, SeptError
from sept_lib.flake import Flake
from sept_lib.machines.machines import Machine
from sept_lib.nix import nix_build, nix_command, nix_metadata
from sept_lib.ssh.localhost import LocalHost
from sept_lib.ssh.remote import Remote

if TYPE_CHECKING:
    from sept_lib.ssh.host import Host

log = logging.getLogger(__name__)


def _nix_options_from_machine(machine: Machine) -> list[str]:
    """Build the common nix CLI options from a Machine's flake config."""
    return [
        "--show-trace",
        "--option",
        "keep-going",
        "true",
        "--option",
        "accept-flake-config",
        "true",
        "-L",
        *(machine.flake.nix_options or []),
    ]


def is_local_input(node: dict[str, dict[str, str]]) -> bool:
    locked = node.get("locked")
    if not locked:
        return False
    # matches path and git+file://
    local = (
        locked["type"] == "path"
        # local vcs inputs i.e. git+file:///
        or re.match(r"^file://", locked.get("url", "")) is not None
    )
    if local:
        print(f"[WARN] flake input has local node: {json.dumps(node)}")
    return local


SshAuthContext = Literal["upload_sources", "copy_closure"]

_GUIDE_URL = guides_url("guides/ssh-agent-forwarding")


def _check_ssh_auth_error(
    error: SeptError,
    machine: Machine,
    context: SshAuthContext,
    *,
    build_host: "Host | None" = None,
    target_host: "Host | None" = None,
) -> None:
    """Detect SSH authentication failures and print guidance.

    Only stderr is inspected, to avoid false positives from build output.

    ``context`` indicates which SSH hop failed and selects the guidance
    message:

    - ``"upload_sources"`` — workstation -> build host (during
      ``nix copy`` / ``nix flake archive`` of the flake sources).
    - ``"copy_closure"`` — build host -> target host (during the
      closure copy that runs after ``nix build``).

    ``build_host`` and ``target_host`` are the resolved SSH endpoints.
    When provided, their ``target`` strings (``user@address``) are shown
    in the guidance so users know exactly which hop failed.
    """
    if not isinstance(error, SeptCmdError):
        return

    stderr = error.cmd.stderr
    build_label = build_host.target if build_host is not None else "<build host>"
    target_label = target_host.target if target_host is not None else "<target host>"
    guide_link = hyperlink_same_text_and_url(_GUIDE_URL)
    host_key_link = hyperlink_same_text_and_url(f"{_GUIDE_URL}#host-key-verification")

    # 1) Host key verification failed — the remote's key is not in the
    #    relevant known_hosts file yet. Suggest --host-key-check
    #    accept-new, which propagates into NIX_SSHOPTS and lets the
    #    nested SSH trust the key on first use.
    if "Host key verification failed" in stderr:
        match context:
            case "copy_closure":
                machine.warn(
                    f"\nHost key verification failed while build host "
                    f"`{build_label}` tried to SSH into target host "
                    f"`{target_label}` to copy the system closure. The "
                    "target's host key is not in the build host's "
                    "`~/.ssh/known_hosts`, which is separate from your "
                    "workstation's.\n"
                    "\n"
                    "Re-run with `--host-key-check accept-new` to trust the "
                    "key on first use. Sept propagates the flag into the "
                    "nested SSH the build host opens to the target, so "
                    "first deploy succeeds and the key is recorded on the "
                    "build host for subsequent runs.\n"
                    "\n"
                    f"See {host_key_link} for details."
                )
            case "upload_sources":
                machine.warn(
                    f"\nHost key verification failed while connecting to build "
                    f"host `{build_label}` to upload flake sources. The "
                    "build host's key is not in your workstation's "
                    "`~/.ssh/known_hosts`.\n"
                    "\n"
                    "Re-run with `--host-key-check accept-new` to trust the "
                    "key on first use.\n"
                    "\n"
                    f"See {host_key_link} for details."
                )
        return

    # 2) SSH authentication failed (key not accepted on the remote).
    ssh_auth_indicators = [
        "Permission denied (publickey",
        "fatal: Could not read from remote repository",
    ]
    if not any(indicator in stderr for indicator in ssh_auth_indicators):
        return

    match context:
        case "copy_closure":
            machine.warn(
                f"\nSSH authentication from build host `{build_label}` to "
                f"target host `{target_label}` failed while copying the system "
                "closure.\n"
                "\n"
                "When `deploy.buildHost` is set, the build host opens its own SSH "
                "connection to the target host. That connection needs credentials "
                "the target host accepts.\n"
                "\n"
                "You have two options:\n"
                "\n"
                f"1. Install a dedicated SSH key on `{build_label}` and authorize "
                f"it on `{target_label}` (recommended).\n"
                "2. Enable SSH agent forwarding so the build host reuses your "
                "workstation's keys:\n"
                f"   `inventory.machines.{machine.name}.deploy.forwardAgent = true;`\n"
                "\n"
                f"See {guide_link} for the full walkthrough."
            )
        case "upload_sources":
            machine.warn(
                f"\nSSH authentication to build host `{build_label}` failed while "
                "uploading flake sources.\n"
                "\n"
                "Verify that your local user can open a plain SSH session to the "
                "build host before retrying:\n"
                "\n"
                f"    ssh {build_label}\n"
                "\n"
                "If you deploy with a separate `deploy.buildHost`, see "
                f"{guide_link} for the recommended key setup."
            )


def _flake_store_path(flake: Flake, flake_data: dict[str, Any] | None = None) -> str:
    """Return the store path of the flake's top-level source.

    ``nix flake metadata`` reports it as ``path`` for clients that copy the
    flake into the store on evaluation. Clients evaluating with lazy trees
    (e.g. Determinate Nix) omit the key; fall back to the store path from
    ``Flake.prefetch`` (``nix flake prefetch``), which materializes the source
    in the store with the flake's nix options.
    """
    if flake_data is None:
        flake_data = nix_metadata(flake.identifier)
    if "path" in flake_data:
        return flake_data["path"]
    if flake.store_path is None:
        flake.prefetch()
    if flake.store_path is None:
        msg = f"Failed to determine store path of flake {flake.identifier}"
        raise SeptError(msg)
    return flake.store_path


def upload_sources(machine: Machine, remote: Remote, upload_inputs: bool) -> str:
    """Upload the flake sources to a remote build host.

    This uses ``nix copy`` or ``nix flake archive`` to transfer the flake
    (and optionally its inputs) to the remote machine where the build will
    happen.  It must not be called when building locally — the sources are
    already present in that case.
    """
    env = remote.nix_ssh_env(os.environ.copy())

    flake_url = machine.flake.identifier
    flake_data = nix_metadata(flake_url)
    has_path_inputs = any(
        is_local_input(node) for node in flake_data["locks"]["nodes"].values()
    )

    if not has_path_inputs and not upload_inputs:
        # Just copy the flake to the remote machine, we can substitute other inputs there.
        path = _flake_store_path(machine.flake, flake_data)
        remote_url = remote.ssh_url(scheme="ssh-ng")
        cmd = nix_command(
            [
                "copy",
                "--to",
                remote_url,
                "--no-check-sigs",
                path,
            ],
        )
        try:
            run(
                cmd,
                RunOpts(
                    env=env,
                    needs_user_terminal=True,
                    error_msg="failed to upload sources",
                    prefix=machine.name,
                ),
            )
        except SeptError as e:
            _check_ssh_auth_error(
                e, machine, context="upload_sources", build_host=remote
            )
            raise
        return path

    # Slow path: we need to upload all sources to the remote machine
    # Don't use ssh-ng here. It makes `flake archive` fail, despite root@..., with:
    #   cannot add path '/nix/store/...' because it lacks a signature by a trusted key
    # The issue is the missing `--no-check-sigs` option in `nix flake archive`.
    remote_url = remote.ssh_url(scheme="ssh")
    cmd = nix_command(
        [
            "flake",
            "archive",
            "--to",
            remote_url,
            "--json",
            flake_url,
        ],
    )
    try:
        proc = run(
            cmd,
            RunOpts(
                env=env,
                needs_user_terminal=True,
                error_msg="failed to upload sources",
                prefix=machine.name,
            ),
        )
    except SeptError as e:
        _check_ssh_auth_error(e, machine, context="upload_sources", build_host=remote)
        raise

    try:
        return json.loads(proc.stdout)["path"]
    except (json.JSONDecodeError, OSError) as e:
        msg = f"failed to parse output of {shlex.join(cmd)}: {e}\nGot: {proc.stdout}"
        raise SeptError(msg) from e


def _nixos_build(
    machine: Machine,
    flake_store_path: str,
    build_host: "Host",
    nix_options: list[str],
) -> str:
    """Build the NixOS system toplevel on the build host.

    Returns the store path of the built system configuration.
    """
    attr = f'{flake_store_path}#nixosConfigurations."{machine.name}".config.system.build.toplevel'
    # local=False when the build runs on a remote host, so that
    # host-specific flags like --store (test suite) are omitted.
    cmd = nix_build([attr, *nix_options], local=not isinstance(build_host, Remote))

    ret = build_host.run(
        cmd,
        RunOpts(
            check=False,
            log=Log.BOTH,
            msg_color=MsgColor(stderr=AnsiColor.DEFAULT),
            needs_user_terminal=True,
            prefix=machine.name,
        ),
    )

    if is_async_cancelled():
        msg = "Build cancelled"
        raise SeptError(msg)

    if ret.returncode != 0:
        if "… while fetching the input" in ret.stderr:
            msg = (
                "Detected potential issue when fetching flake inputs on remote."
                "\nTry running the update with --upload-inputs to prefetch inputs "
                "locally and upload them instead."
            )
            raise SeptError(msg)

        msg = f"nix build failed for '{machine.name}' (exit code {ret.returncode})."
        raise SeptError(msg)

    # nix build --print-out-paths outputs the store path to stdout
    config_path = ""
    for line in reversed(ret.stdout.splitlines()):
        stripped = line.strip()
        if stripped.startswith("/nix/store/"):
            config_path = stripped
            break

    if not config_path:
        msg = (
            f"Could not find /nix/store path in nix build output.\n"
            f"stdout: {ret.stdout!r}"
        )
        raise SeptError(msg)

    return config_path


def _copy_closure(
    config_path: str,
    build_host: "Host",
    target_host: "Host",
    machine_name: str,
    extra_env: dict[str, str] | None = None,
) -> None:
    """Copy the system closure from the build host to the target host.

    Only needed when the build host differs from the target host.
    """
    if not isinstance(target_host, Remote):
        # Target is local — the store path should already be present
        return

    target_url = target_host.ssh_url(scheme="ssh-ng")
    # local=False when the copy runs on a remote build host, so that
    # host-specific flags like --store (test suite) are omitted.
    cmd = nix_command(
        [
            "copy",
            "--to",
            target_url,
            "--no-check-sigs",
            config_path,
        ],
        local=not isinstance(build_host, Remote),
    )

    build_host.run(
        cmd,
        RunOpts(
            log=Log.BOTH,
            needs_user_terminal=True,
            error_msg=f"failed to copy closure to {target_host.target}",
            prefix=machine_name,
        ),
        extra_env=extra_env,
    )


def _nixos_activate(
    config_path: str,
    target_host_root: "Host",
    machine_name: str,
    install_bootloader: bool = False,
    specialisation: str | None = None,
) -> None:
    """Set the system profile, register the boot entry, and try live-switching.

    Strategy:
    1. Set the system profile (``nix-env --set``).
    2. Run ``switch-to-configuration boot`` — this always registers the new
       generation in the bootloader so the next reboot picks it up.
    3. Try ``switch-to-configuration switch`` to activate immediately.
       If it fails because of switch inhibitors (critical component changes
       like dbus/systemd), report the failure with a reboot suggestion
       instead of retrying blindly.

    Uses ``systemd-run --pipe --quiet`` so the activation survives SSH
    connection drops, while still streaming stdout/stderr back to us
    directly (no background ``journalctl`` relay, no race condition).
    ``--quiet`` only suppresses systemd-run's own status lines; the
    unit's output flows through ``--pipe`` unaffected.
    """
    # Verify the build output looks like a valid NixOS system before
    # committing it to the profile.  nixos-rebuild checks for
    # ``nixos-version``. We replicate that safety check here.
    ret = target_host_root.run(
        ["test", "-e", f"{config_path}/nixos-version"],
        RunOpts(check=False, prefix=machine_name),
    )
    if ret.returncode != 0:
        msg = (
            f"The build output at {config_path} does not look like a valid "
            f"NixOS system configuration (missing nixos-version). "
            f"Refusing to activate."
        )
        raise SeptError(msg)

    # Set the system profile so the new generation survives a reboot.
    target_host_root.run(
        [
            "nix-env",
            "-p",
            "/nix/var/nix/profiles/system",
            "--set",
            config_path,
        ],
        RunOpts(
            log=Log.BOTH,
            prefix=machine_name,
        ),
    )

    switch_bin = (
        f"{config_path}/specialisation/{specialisation}"
        if specialisation
        else config_path
    ) + "/bin/switch-to-configuration"

    # Build the systemd-run wrapper command.
    # --pipe:    connect unit's stdin/stdout/stderr to our own, so output
    #            is streamed directly — no need for a journalctl sidecar.
    # --wait:    block until the unit finishes (implicit with --pipe).
    # --quiet:   suppress systemd-run's own status lines (runtime, CPU,
    #            memory, etc.); the unit's stdout/stderr still flows
    #            through --pipe unaffected.
    # --collect: remove the transient unit after it finishes.
    # Include a random suffix to avoid conflicts with a previous run that
    # may still be shutting down (e.g. after Ctrl-C).
    def switch_cmd(action: str) -> list[str]:
        unit = f"sept-{action}-{machine_name}-{uuid.uuid4().hex[:8]}"
        cmd = [
            "systemd-run",
            "--pipe",
            "--wait",
            "--quiet",
            "--collect",
            "--no-ask-password",
            "--service-type=exec",
            f"--unit={unit}",
            "-E",
            "LOCALE_ARCHIVE",
            "-E",
            f"NIXOS_INSTALL_BOOTLOADER={'1' if install_bootloader else '0'}",
        ]
        # Forward NIXOS_NO_CHECK so users can force past switch
        # inhibitors when they know what they're doing.  Use the
        # KEY=VALUE form so the value survives the SSH hop — bare
        # `-E NIXOS_NO_CHECK` only inherits from the remote shell's
        # environment, which doesn't have it.
        nixos_no_check = os.environ.get("NIXOS_NO_CHECK")
        if nixos_no_check:
            cmd += ["-E", f"NIXOS_NO_CHECK={nixos_no_check}"]
        cmd += ["--", switch_bin, action]
        return cmd

    # --- Step 1: Register the new generation in the bootloader. --------
    # This ensures the machine boots into the new config even if the live
    # switch below fails.  ``boot`` never triggers switch inhibitors.
    boot_ret = target_host_root.run(
        switch_cmd("boot"),
        RunOpts(
            check=False,
            log=Log.BOTH,
            prefix=machine_name,
        ),
    )
    if boot_ret.returncode != 0:
        msg = (
            f"switch-to-configuration boot failed on '{machine_name}' "
            f"(exit code {boot_ret.returncode}). See above for details."
        )
        raise SeptError(msg)

    # --- Step 2: Try to live-switch into the new configuration. --------
    switch_ret = target_host_root.run(
        switch_cmd("switch"),
        RunOpts(
            check=False,
            log=Log.BOTH,
            prefix=machine_name,
        ),
    )

    if switch_ret.returncode == 0:
        return

    # Check whether the failure is due to switch inhibitors.
    combined_output = (switch_ret.stdout or "") + (switch_ret.stderr or "")
    if "Pre-switch check" in combined_output or "switchInhibitors" in combined_output:
        msg = (
            f"Live-switching '{machine_name}' was blocked by switch inhibitors "
            f"(critical system components changed).\n"
            f"The new configuration has been registered for the next boot.\n"
            f"Please reboot '{machine_name}' to complete the update.\n"
            f"To force a live switch despite inhibitors, re-run with --no-check."
        )
        raise SeptError(msg)

    # Not an inhibitor failure — could be SSH drop or real error.
    # Retry once (switch-to-configuration is idempotent).
    log.info("activation returned %d — retrying", switch_ret.returncode)
    retry_ret = target_host_root.run(
        switch_cmd("switch"),
        RunOpts(
            check=False,
            log=Log.BOTH,
            prefix=machine_name,
        ),
    )
    if retry_ret.returncode == 0:
        return

    # Final check: the activation may have actually succeeded despite SSH
    # reporting failure (e.g. connection dropped after activation finished).
    check = target_host_root.run(
        ["readlink", "/run/current-system"],
        RunOpts(check=False, prefix=machine_name),
    )
    if check.returncode == 0 and check.stdout.strip() == config_path:
        log.info("target is already running %s — activation succeeded", config_path)
        return

    msg = (
        f"switch-to-configuration failed on '{machine_name}' "
        f"(exit code {retry_ret.returncode}). See above for details."
    )
    raise SeptError(msg)


def run_machine_update(
    machine: Machine,
    target_host: Remote | LocalHost,
    build_host: Remote | LocalHost | None = None,
    upload_inputs: bool = False,
    specialisation: str | None = None,
) -> None:
    """Update an existing machine.

    For NixOS machines the build → copy → profile → activate pipeline is
    executed directly (no nixos-rebuild).

    Args:
        machine: The Machine instance to deploy.
        target_host: Remote object representing the target host for deployment.
        build_host: Optional Remote object representing the build host.
        upload_inputs: Whether to upload flake inputs from the local.
        specialisation: Activates given specialisation

    Raises:
        SeptError: If the machine is not found in the inventory or if there are issues with
            generating vars.

    """
    with ExitStack() as stack:
        _target_host: Host = cast(
            "Host", stack.enter_context(target_host.host_connection())
        )
        _build_host: Host
        # If no build host is specified, use the target host as the build host.
        if build_host is None:
            _build_host = _target_host
        else:
            _build_host = cast(
                "Host", stack.enter_context(build_host.host_connection())
            )

        # Some operations require root privileges on the target host.
        target_host_root = stack.enter_context(_target_host.become_root())

        # Upload secrets to the target host using root
        upload_secret_vars(machine, target_host_root)

        # Upload the flake's source to the build host.  When building
        # locally the sources are already present, so we only need the
        # flake store path for the --flake argument.
        if isinstance(_build_host, Remote):
            flake_store_path = upload_sources(machine, _build_host, upload_inputs)
        else:
            flake_store_path = _flake_store_path(machine.flake)

        _update_nixos(
            machine=machine,
            flake_store_path=flake_store_path,
            build_host=_build_host,
            target_host=_target_host,
            target_host_root=target_host_root,
            specialisation=specialisation,
        )


def _update_nixos(
    machine: Machine,
    flake_store_path: str,
    build_host: "Host",
    target_host: "Host",
    target_host_root: "Host",
    specialisation: str | None,
) -> None:
    """Build → copy → profile → activate pipeline for NixOS machines."""
    nix_options = _nix_options_from_machine(machine)

    # If we build on the target host, we need to become root for building.
    # We are not using --use-remote-sudo here, so that our sudo ask proxy
    # works: https://git.clan.lol/clan/clan-core/pulls/3642
    if build_host is target_host:
        build_host = target_host_root

    # 1. Build — no NIX_SSHOPTS needed, nix build doesn't SSH anywhere.
    config_path = _nixos_build(
        machine=machine,
        flake_store_path=flake_store_path,
        build_host=build_host,
        nix_options=nix_options,
    )

    if is_async_cancelled():
        return

    # 2. Copy closure to target (only when build host ≠ target host).
    #    NIX_SSHOPTS carries the SSH options that ``nix copy`` needs to
    #    reach the target (e.g. ProxyCommand).
    if build_host is not target_host_root:
        copy_env: dict[str, str] | None = (
            target_host.nix_ssh_env(control_master=False)
            if isinstance(target_host, Remote)
            else None
        )
        try:
            _copy_closure(
                config_path=config_path,
                build_host=build_host,
                target_host=target_host_root,
                machine_name=machine.name,
                extra_env=copy_env,
            )
        except SeptError as e:
            _check_ssh_auth_error(
                e,
                machine,
                context="copy_closure",
                build_host=build_host,
                target_host=target_host_root,
            )
            raise

    if is_async_cancelled():
        return

    # 3 + 4. Set profile and activate
    _nixos_activate(
        config_path, target_host_root, machine.name, specialisation=specialisation
    )
