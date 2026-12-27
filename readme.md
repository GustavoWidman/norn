<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/tree-dark.webp">
  <img src="docs/img/tree-light.webp" width="704" alt="a wide old tree drawn in characters, with dns record types carved among its roots: A, AAAA, CNAME, TXT">
</picture>

# norn

dns records, carved into nix instead of clicked into a dashboard.

[![release](https://img.shields.io/github/v/release/GustavoWidman/norn?label=release&color=1f8a55)](https://github.com/GustavoWidman/norn/releases)
[![runs on nixos and macos](https://img.shields.io/badge/runs_on-nixos_%7C_macos-5d6675)](#setting-it-up)
[![license: mit](https://img.shields.io/badge/license-mit-5d6675)](LICENSE)

</div>

you write a cloudflare dns record next to the service that needs it:

```nix
services.grafana.enable = true;
cloudflare.dns."grafana.example.com".a.proxied = true;
```

the machine that runs the service puts the record in cloudflare when you deploy it, pointed at itself. take the service off that machine and the record leaves with it.

```mermaid
flowchart LR
  a["<b>you</b><br>declare a record<br>next to its service"] --> b["<b>the build</b><br>checks it against<br>every other machine"]
  b --> c["<b>the switch</b><br>the machine writes<br>its own records"]
  c --> d["<b>every 5 minutes</b><br>it looks again, and<br>repairs what drifted"]
```

norn is for a fleet of nixos machines and macs that live in one flake, with their domains on cloudflare. it runs on every one of them, and none of them talks to another.

named after the norns, who carve what will be into the roots of yggdrasil. this one mostly carves `A` records, but the spirit is there.

## why

the cloudflare dashboard is where dns records go to rot. nobody remembers who made `s3.cache`, whether anything still uses it, or why it points at a box that has been reinstalled twice since. the fleet already knows which machine serves what, so the fleet should be the one saying so.

terraform could do this, but terraform wants a state file, a plan/apply ritual and somewhere to run from. norn keeps no state about records at all. who owns a record is written on the record itself.

## who owns a record

norn signs every record it writes, in the record's comment. that's how a machine knows what's its own, straight from cloudflare:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/zone-dark.svg">
  <img src="docs/img/zone-light.svg" alt="six records of one cloudflare zone. two carry the comment of web-1 and only web-1 writes them. one carries mail-1's and only mail-1 writes it. one carries the fleet's, and the whole fleet shares it. one has a note a person wrote and one has no comment, and norn leaves both to you.">
</picture>

a machine only updates and deletes the records with its own name on them. it leaves alone the ones another machine signed, the ones with a note a person wrote, and any mark it can't read.

there's one way to hand norn a record that already exists. if it has no comment and says exactly what you declared, norn can claim it by signing it.

it manages `A`, `AAAA`, `CNAME`, `MX` and `TXT` records. everything else in the zone (`NS`, `SRV`, `CAA` and friends) is never touched.

## moving in

norn does nothing to your dns until you tell it to. `services.norn.mode` has three steps, and you take them in order:

- **`report`** (the default) reads cloudflare and logs what it would do. it couldn't write even if it wanted to: the client it builds has no way to send anything but a read, and the compiler checks that.
- **`adopt`** signs the records you already have and changes nothing else about them.
- **`enforce`** does everything. it creates what's missing, updates what drifted and deletes signed records nobody declares anymore.

so you deploy everything in `report` and read the plan, switch to `adopt` so norn claims what's already there, and move to `enforce` once the plan only says what you expect.

even then it's careful. it never creates a record where somebody else's sits on the same name and type, and never deletes one while its replacement is blocked. a run that would delete more than 10 records (`services.norn.maxDeletes`) deletes none of them, so a bad commit can't wipe a zone. raise the cap for the one deploy that really means it.

## setting it up

add the flake and import the module on every machine:

```nix
inputs.norn.url = "github:GustavoWidman/norn/stable";

# in the modules of each machine
norn.nixosModules.default   # nixos
norn.darwinModules.default  # macos
```

the rest is wired up once, in a module all of them import:

```nix
{ config, lib, self, ... }:
{
  cloudflare.zones = [ "example.com" "example.org" ];

  services.norn = {
    enable = true;
    mode = "report";
    tokenFile = config.age.secrets.cloudflare-token.path;
    # every machine's claims, by host name, so each build can check the others
    peers = lib.mapAttrs (_: machine: machine.config.cloudflare.claims) (
      self.nixosConfigurations // self.darwinConfigurations
    );
    # the commit time of the configuration, for the records the fleet shares
    revision = if self ? rev then self.lastModified else null;
  };
}
```

and each machine says where it is:

```nix
cloudflare.address.ipv4 = "203.0.113.7";
```

the token needs zone read and dns edit on your zones. keep it in a secret (agenix, sops-nix, whatever you like). only its path ends up in the nix store.

[docs/running.md](docs/running.md) has the units it runs as, what happens when cloudflare is having a bad day, and how to get told when norn is in trouble.

## declaring records

```nix
# this machine runs the cache, so the cache's records live here too
cloudflare.dns."cache.example.com".a = { }; # points at this machine's address
cloudflare.dns."s3.cache.example.com".a = { };

# the mail server's machine
cloudflare.dns."example.com" = {
  mx = [ { exchange = "mail.example.com"; priority = 10; } ];
  txt = [ "v=spf1 -all" ];
};
```

| type | takes |
| --- | --- |
| `a`, `aaaa` | `addresses` (this machine's own when left out), `proxied`, `ttl` |
| `cname` | `target`, `proxied`, `ttl` |
| `mx` | a list of `{ exchange, priority }`, each with a `ttl` if you want one |
| `txt` | a list of strings, or of `{ text, ttl }` |

a ttl is `"auto"` (the default) or 60 to 86400 seconds. a proxied record's ttl is always `"auto"`.

every build sees what every other machine claims, so mistakes stop there. a machine's build fails when:

- two machines claim the same name and type, or a machine and the fleet do.
- a `CNAME` shares its name with anything, on any machine or in the fleet.
- the machines don't agree on the records they share.
- a machine declares records but doesn't run norn, so nothing would apply them.
- a name is misspelled or outside every zone, an address isn't one, or a ttl is out of range.

## seeing what it would do

the module puts `norn` on the path, already pointed at the machine's own records, token and state:

```bash
# what would this machine do right now? reads only, writes nothing
sudo norn report

# the same, plus records already in line and other machines' records
sudo norn report --verbose

# how did the last run go? exits 1 once runs have been failing, or haven't
# happened at all, for more than 30 minutes
sudo norn status
```

a report looks like this:

```text
norn report · web-1 · configured mode report · 3 scopes, 6 objects read in 1.8ms
fleet scope: write at t=1794942959; with no rollout file, no retiring object is deleted

dns record · example.com
  adopt      web-1  A      cache.example.com            192.0.2.10  dns only
  create     web-1  A      s3.cache.example.com         192.0.2.10  dns only
  blocked    web-1  A      grafana.example.com          192.0.2.10  proxied
                    an object norn does not own sits in this slot; adopt or remove it first; there now: A      grafana.example.com 192.0.2.99  proxied
  untouched         TXT    _acme-challenge.example.com  "Zq1mP0aJx4sV8tN2cR6yB3uL9wE5kH7dG0fA2oI4"  ttl 120
  create     fleet  CNAME  tunnel.example.com           abc.cfargotunnel.com  proxied
  untouched         A      grafana.example.com          192.0.2.99  proxied
  untouched         A      status.example.com           192.0.2.1  proxied  # has a comment

dns record · example.net
  untouched         A      example.net                  192.0.2.20  proxied

dns record · example.org
  untouched         A      example.org                  192.0.2.30  dns only

1 to adopt · 0 to update · 0 to delete · 2 to create · 0 to retire · 0 to restore · 0 held · 0 withheld · 1 blocked · 5 untouched · 0 others' · 0 kept
nothing was written: report only reads. adopt writes the mark into a record's comment and changes nothing else
```

## what the whole fleet shares

some records belong to no one machine. a cloudflare tunnel's `CNAME` is the usual one: every server connects to the tunnel, and none of them should own its name. those go in `cloudflare.fleet.dns`, in a module every machine imports:

```nix
cloudflare.fleet.dns."coeus.example.com".cname = {
  target = "<tunnel id>.cfargotunnel.com";
  proxied = true;
};
```

any machine can write them, and the hard part is that a fleet never runs one configuration all at once. a deploy goes one machine after another, and a laptop comes back from a week in a bag with last week's opinions. so a shared record is signed with the commit time of the configuration that wrote it, and a machine on an older commit stands down. [docs/fleet.md](docs/fleet.md) has the rules, and what your deploy tool has to say before norn deletes a shared record.

workers and their routes are shared the same way. mine puts an offline page in front of a site when its tunnel is down, since cloudflare's free plan won't let you change that page:

```nix
cloudflare.account = "0123456789abcdef0123456789abcdef";
cloudflare.fleet.workers.coeus-offline = {
  module = "${offline-page}/worker.js";
  compatibilityDate = "2026-11-01";
  routes = [ "coeus.example.com/*" ];
};
```

[docs/workers.md](docs/workers.md) explains how norn keeps track of them.

## sharp edges

a few things norn deliberately leaves to you:

- **moving a record to another machine leaves a gap.** the old machine deletes it on its next run, and the new one may only create it on the run after that, so the name can answer nothing for up to one sweep (5 minutes), plus however long resolvers cache the gap. the same goes for moving a record between a machine and the fleet. move records at a quiet moment.
- **a type change can still blink.** turning an `A` into a `CNAME` is a delete and a create, sent back to back. if cloudflare refuses the create, or the run dies between the two, the name stays empty until the next sweep.
- **dropping a zone from `cloudflare.zones` orphans its records.** norn stops reading the zone, so the records it marked there stay exactly as they are, unmanaged, until you remove them by hand. add the zone back and norn picks them up again.
- **renaming a machine orphans its marks too.** the old records still say `host=<old name>`, so they block the new name's declarations (the report says who owns what) until you delete them or clear their comments.
- **a failing norn is quiet.** runs always exit 0, so nothing shows up in `systemctl --failed`, and norn sends no alert of its own. `sudo norn status` and [a prometheus gauge](docs/running.md#health) both know. somebody still has to look.

the shared records and the workers have sharp edges of their own, at the end of [docs/fleet.md](docs/fleet.md#sharp-edges) and [docs/workers.md](docs/workers.md#sharp-edges).

## file structure

```text
.
├── .github/           # checks for every pull request, releases to the cache
├── docs/              # shared records, workers, running it
├── flake.nix          # the package, the modules, the checks and a dev shell
├── nix/
│   ├── package.nix    # the crane build, with the tests and clippy as checks
│   ├── checks.nix     # the module's assertions, over small fake fleets
│   ├── test.nix       # the nixos units, booted in a vm
│   └── modules/
│       ├── common.nix # cloudflare.* and services.norn, for both platforms
│       ├── nixos.nix  # norn.service and the sweep timer
│       └── darwin.nix # the launchd daemon
└── src/
    ├── bin/norn.rs    # the cli
    ├── run.rs         # converge, report, check and status
    ├── plan.rs        # what to adopt, update, delete and create. pure
    ├── gate.rs        # whether a run may write the fleet's shared records
    ├── kind.rs        # what a kind of cloudflare object has to describe
    ├── dns/           # the first kind: record values, marks, the wire format
    ├── workers/       # worker scripts and routes: values, the tag mark, uploads
    ├── cloudflare/    # the api client, read-only or read-write by type
    ├── desired.rs     # what a machine declares, as its module renders it
    ├── model.rs       # host names, owners, revisions, domain names and zones
    ├── report.rs      # the printed plan
    ├── status.rs      # status.json and the health textfile
    └── test/          # an in-memory cloudflare, and the tests that use it
```

dns records and workers are two kinds of object. cloudflare sells plenty of other things to forget about in a dashboard, and `kind.rs` is where the next one plugs in.

## releases

`stable` is a branch that moves to each release once its builds are in the cache. follow it, add the cache, and none of your machines has to compile norn:

```nix
nix.settings = {
  substituters = [ "https://cache.r3dlust.com" ];
  trusted-public-keys = [
    "cache.r3dlust.com-1:Wdkf9mes2ued0P7C7CL3Jax1b4KPuJwQpM3h4G/Z+yI="
  ];
};
```

it has builds for x86_64-linux, aarch64-linux and aarch64-darwin. leave norn's own `nixpkgs` alone (no `inputs.nixpkgs.follows`), though. the cache holds the build of norn's exact inputs, and a different nixpkgs means a different build, which every machine then gets to compile for itself.

the cache's own address is a dns record too. it was there before norn was, so the snake only has to eat its tail once.

## hacking on it

```bash
nix develop        # the toolchain
cargo test         # the tests, against a fake in-memory cloudflare
nix flake check    # the tests, clippy, the package and the module checks,
                   # plus a vm test of the nixos units on linux
```

the tests never talk to the real cloudflare. `src/test/fake.rs` answers like it does, paging, 404s and all, and logs every request, so a test can assert that `report` sent nothing but reads.

a pull request runs every check on all three systems, except the vm test, which needs kvm and only runs on x86_64-linux. its commits follow conventional commits, and it raises the version in `Cargo.toml` unless it's labeled `no-release`. a new version on `main` gets built, cached and tagged by ci.

---

you can still edit norn's records in the cloudflare dashboard if you really want to. once it's enforcing, it'll just put them back within five minutes, like a disappointed parent.
