# User Firewall Module

This NixOS module blocks direct internet access for normal (non-system) users. They can still reach local services and VPN interfaces. It covers IPv4 and IPv6 and works with both the iptables and the nftables backend.

## Installation

Add the module to your NixOS configuration:

```nix
{
  imports = [
    self.inputs.clan-core.nixosModules.user-firewall
  ];
}
```

Importing the module enables it. It restricts all normal users except those listed in `exemptUsers`.

## Configuration

### Basic Usage

```nix
{
  networking.user-firewall = {
    exemptUsers = [ "alice" ]; # Users who can access the internet
  };
}
```

### Full Configuration Example

```nix
{
  networking.user-firewall = {
    # Users who are exempt from network restrictions
    exemptUsers = [
      "alice"
      "admin"
    ];

    # Network interfaces that all users can use
    # Default includes common VPN interfaces
    allowedInterfaces = [
      "lo" # localhost (required for local services)
      "tun*" # OpenVPN, OpenConnect
      "wg*" # WireGuard (wg0, wg-home, etc.)
      "tailscale*" # Tailscale
      # Add custom interfaces as needed
    ];
  };
}
```

## How It Works

Outgoing packets from restricted users are rejected unless they leave through an allowed interface. With iptables the rules are in the chain `user-firewall-output`, which `OUTPUT` jumps to; with nftables they are in the table `inet user-firewall`.

A trailing `*` in an interface name matches any characters: `wg*` matches `wg0` and `wg-home`.

## Default Allowed Interfaces

- `lo` - Loopback (localhost access)
- `tun*` - OpenVPN, OpenConnect
- `tap*` - OpenVPN (bridged mode)
- `wg*` - WireGuard
- `tailscale*` - Tailscale
- `zt*` - ZeroTier
- `hyprspace` - Hyprspace
- `vpn*` - Generic VPN interfaces
- `ipsec*` - IPsec
- `nebula*` - Nebula mesh network
- `tinc*` - Tinc VPN
- `edge*` - n2n
- `ham0` - Hamachi
- `easytier` - EasyTier
- `mycelium` - Mycelium

## Use Cases

### 1. Public Kiosk Systems

Restrict users to only access local services:

```nix
{
  networking.user-firewall = {
    allowedInterfaces = [ "lo" ]; # Only localhost
    exemptUsers = [ ]; # No exempt users
  };
}
```

### 2. Corporate Workstations

Force all traffic through corporate VPN:

```nix
{
  networking.user-firewall = {
    allowedInterfaces = [
      "lo"
      "wg-corp"
    ];
    exemptUsers = [ "sysadmin" ];
  };
}
```

## Testing

```bash
# Run iptables backend test
nix build .#checks.x86_64-linux.nixos-test-user-firewall-iptables

# Run nftables backend test
nix build .#checks.x86_64-linux.nixos-test-user-firewall-nftables
```

## Troubleshooting

### Check Active Rules

The output includes packet counters for each firewall rule.

For iptables:

```bash
sudo iptables -L user-firewall-output -n -v
sudo ip6tables -L user-firewall-output -n -v
```

For nftables:

```bash
sudo nft list table inet user-firewall

# Watch counters in real-time
sudo watch -n1 'nft list table inet user-firewall'
```

Check which rule your VPN traffic is hitting. If packets are being rejected, verify:

1. Your VPN interface name matches the patterns in `allowedInterfaces`
2. Your user is listed in `exemptUsers` if needed

To see your current network interfaces:

```bash
ip link show | grep -E '^[0-9]+:'
```

### Common Issues

1. **Service Connection Failures**: If local services fail to connect, ensure `lo` is in `allowedInterfaces`.

2. **VPN Not Working**: Check that your VPN interface name matches the patterns in `allowedInterfaces`. You can find your interface name with `ip link show`.

3. **User Still Has Access**: Verify the user is a normal user (not a system user) and not in `exemptUsers`.

## Security Considerations

- This module provides defense in depth but should not be the only security measure
- System users (like `nginx`, `systemd-*`) are not restricted
- Root user always has full network access
- Restrictions apply at the packet filter level, not application level

## Limitations

- Requires `networking.firewall.enable = true`
- Cannot restrict system users or root
- Interfaces are matched by name only, so any interface whose name fits an allowed pattern is allowed, including one created later
