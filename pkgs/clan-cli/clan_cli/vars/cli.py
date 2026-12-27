# !/usr/bin/env python3
import argparse

from clan_cli.help import HelpFormatter
from clan_cli.hyperlink import help_hyperlink
from clan_lib.docs import guides_url

from .add_machine_key import register_add_machine_key_parser
from .check import register_check_parser
from .cp import register_cp_parser
from .fix import register_fix_parser
from .generate import register_generate_parser
from .get import register_get_parser
from .keygen import register_keygen_parser
from .list import register_list_parser
from .set import register_set_parser
from .upload import register_upload_parser


# takes a (sub)parser and configures it
def register_parser(parser: argparse.ArgumentParser) -> None:
    subparser = parser.add_subparsers(
        title="command",
        description="the command to run",
        help="the command to run",
        required=True,
    )

    keygen_parser = subparser.add_parser(
        "keygen",
        help="initialize sops keys for vars",
        epilog=(
            """
This subcommand allows initializing sops keys for vars.
This creates the file ~/.config/sops/age/keys.txt

             """
        ),
        formatter_class=HelpFormatter,
    )
    register_keygen_parser(keygen_parser)

    add_machine_key_parser = subparser.add_parser(
        "add-machine-key",
        help="add the age public key of a machine",
        epilog=(
            f"""
This subcommand makes a machine decrypt its secrets with a key it already has,
such as its SSH host key. Without one, Clan generates a key for the machine.

The secrets of the machine are encrypted again for the new key.

Examples:

  $ clan vars add-machine-key my-server "$(ssh-keyscan -t ed25519 my-server.example.com | ssh-to-age)"
  Will add the SSH host key of the machine.

  $ clan vars add-machine-key --force [MACHINE] [KEY]
  Will replace the key of the machine.

For more detailed information, visit: {help_hyperlink("secrets", guides_url("guides/vars/sops/secrets"))}
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_add_machine_key_parser(add_machine_key_parser)

    check_parser = subparser.add_parser(
        "check",
        help="check if vars are up to date",
        epilog=(
            """
This subcommand allows checking if all vars are up to date.

Examples:

  $ clan vars check
  Will check vars for all machines.

  $ clan vars check [MACHINE]
  Will check vars for the specified machine.
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_check_parser(check_parser)

    fix_parser = subparser.add_parser(
        "fix",
        help="fix inconsistencies in the vars store",
        epilog=(
            """
This subcommand allows fixing of inconsistencies in the vars store.

Examples:

  $ clan vars fix [MACHINE]
  Will fix vars for the specified machine.
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_fix_parser(fix_parser)

    list_parser = subparser.add_parser(
        "list",
        help="list vars of the clan or of one machine",
        epilog=(
            f"""
Without a machine this subcommand lists every var of the clan as a tree,
grouped into `shared` and `per-machine`.
Each var shows whether it is secret or public, where it is deployed, and
whether it is generated yet. No value is printed.
The deploy state is declared in the module, it is not checked on the machine.

With a machine this subcommand lists all vars of that machine.
The resulting list will be strings terminated by newlines as key-value pairs separated by a space.

This is how an example output might look like:
```
[GENERATOR_NAME/VAR_1] [VALUE_1]
[GENERATOR_NAME/VAR_2] [VALUE_2]
```

Examples:

  $ clan vars list
  Will list all vars of the clan as a tree.

  $ clan vars list [MACHINE]
  Will list vars for the specified machine.
  Secret vars will be masked by ******** and can be queried directly.

  $ clan vars get [MACHINE] [GENERATOR_NAME/VAR]
  This will print secret as well as public vars directly.


For more detailed information, visit: {help_hyperlink("vars", guides_url("guides/vars/intro-to-vars"))}
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_list_parser(list_parser)

    get_parser = subparser.add_parser(
        "get",
        help="get a specific var",
        epilog=(
            f"""
This subcommand allows getting a specific var for a specific machine.

Examples:

    $ clan vars get my-server wifi/ssid
    Will get the var for the specified machine.

For more detailed information, visit: {help_hyperlink("vars", guides_url("guides/vars/vars-custom-generators"))}
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_get_parser(get_parser)

    set_parser = subparser.add_parser(
        "set",
        help="set a specific var",
        epilog=(
            f"""
This subcommand allows setting a specific var for a specific machine.

Examples:

    $ clan vars set my-server wifi/ssid
    Will set the var for the specified machine.

For more detailed information, visit: {help_hyperlink("vars", guides_url("guides/vars/vars-custom-generators"))}
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_set_parser(set_parser)

    cp_parser = subparser.add_parser(
        "cp",
        help="copy a var from one machine to another",
        epilog=(
            f"""
This subcommand allows copying a specific var from one machine to another.
This requires a generator for the specified var to be present in both machines' configurations.

Examples:

    $ clan vars cp old-server new-server wifi/password
    Will copy the Wi-Fi password from old-server to new-server.

For more detailed information, visit: {help_hyperlink("vars", guides_url("guides/vars/vars-custom-generators"))}
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_cp_parser(cp_parser)

    parser_generate = subparser.add_parser(
        "generate",
        help="(re-)generate vars for specific or all machines",
        epilog=(
            f"""
This subcommand allows control of the generation of vars.
Often this function will be invoked automatically on deploying machines,
but there are situations the user may want to have more granular control,
especially for the regeneration of certain vars.

For example an SSH host key generator will generate secret and public vars.
In this case the public vars will be the host's public key.
The secret variable will be the host's private key, which sshd uses
to prove the identity of the machine.


Examples:

  $ clan vars generate
  Will generate vars for all machines.

  $ clan vars generate [MACHINE]
  Will generate vars for the specified machine.

  $ clan vars generate [MACHINE] --generator [GENERATOR]
  Will generate vars for the specified machine for the specified generator.

  $ clan vars generate --generator [GENERATOR] --regenerate
  Will regenerate vars, if they are already generated for a specific generator.
  This is especially useful for resetting certain passwords while leaving the rest
  of the vars for a machine in place.

For more detailed information, visit: {help_hyperlink("vars", guides_url("guides/vars/vars-custom-generators"))}
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_generate_parser(parser_generate)

    parser_upload = subparser.add_parser(
        "upload",
        help="upload secrets for machines",
        epilog=(
            f"""
This subcommand allows uploading secrets to remote machines.

It uploads the secrets that are needed during activation, and the age key of the
machine if Clan manages it.

Examples:

  $ clan vars upload [MACHINE]
  Will upload secrets to a specific machine.

For more detailed information, visit: {help_hyperlink("secrets", guides_url("guides/vars/sops/secrets"))}
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_upload_parser(parser_upload)
