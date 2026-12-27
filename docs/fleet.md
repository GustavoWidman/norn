# fleet records

how machines that run different commits share the same records without fighting over them. the short version is in [the readme](../readme.md#what-the-whole-fleet-shares).

some records belong to no one machine. a cloudflare tunnel's `CNAME` is the usual one: every server connects to the tunnel, and none of them should be the one that owns its name. those go in `cloudflare.fleet.dns`, which takes the same shape as `cloudflare.dns`, except that `a` and `aaaa` list their `addresses`, since there is no one machine to point at:

```nix
# a module every machine imports
cloudflare.fleet.dns."coeus.example.com".cname = {
  target = "<tunnel id>.cfargotunnel.com";
  proxied = true;
};
```

every machine declares the same fleet records, and any of them can write them. the hard part is that they don't all run the same configuration at the same time: a deploy rolls out one machine after another, a machine that was off comes back on whatever it ran before, and a rollback puts an older configuration back. norn sorts this out with the configuration's revision, the commit time of the commit it was built from (`services.norn.revision`, set to `if self ? rev then self.lastModified else null`). a newer commit outranks an older one.

## the stamp

a shared record's mark says which configuration last wrote it: `norn v1 fleet t=<revision>`. a machine writes shared records with its own revision, and leaves alone a shared record that already matches, whatever its stamp. so every change a configuration makes leaves at least one record stamped with its revision, and that is what tells older configurations to stand down.

## the gate

once per run, after reading every zone, and the account when there are workers, norn decides whether this machine may write the fleet's shared objects, records and workers alike. it holds them, in this order, when:

- **the configuration has no revision.** a build from an uncommitted tree never writes shared objects.
- **a zone or the account could not be read.** a newer configuration's objects may be sitting there unseen.
- **the rollout file is unknown.** it's configured but missing, unreadable, or older than its max age.
- **the machine is behind the rollout.** the whole fleet already runs a newer configuration than this one.
- **a shared object carries a newer stamp.** a newer configuration is in charge, and its machines write the shared objects.

otherwise it writes. a held machine still plans the fleet's records and reports every step it would take, each marked held with the reason. being held is the normal state of a machine that is behind or mid-rollout, so a run whose shared records are held counts as `held`, never as failing, and this machine's own records go on as usual.

`norn report` and the journal say once per run what the gate decided:

```text
fleet scope: write at t=1794942959; retiring objects stamped up to t=1794900000 are deleted
fleet scope: hold: the fleet has rolled out t=1794942959, newer than this configuration
```

two machines on the same revision may create the same record at once. cloudflare refuses the second (an identical record, or a `CNAME` beside one), and that machine reports the create as `raced`, not failed. the next run reads what is there.

## the rollout file

`services.norn.rollout.file` points at a json file your deploy tool writes. norn reads two fields and ignores the rest:

```json
{ "committed": 1794942959, "checked": 1794943200 }
```

`committed` is the revision of the newest configuration the whole reachable fleet runs, and `checked` is when (unix seconds) the deploy tool last confirmed it. past `services.norn.rollout.maxAge` (30 minutes) the file counts as unknown and the fleet's records are held. a missing file only holds them: it never fails the unit. the units read it in place as their own unprivileged user, so it has to be readable by every user, and it holds nothing secret. the nixos units hide `/home`, `/root` and `/run/user`, unless the file lives under one of them: then they see those read-only. norn logs a rollout file it can't use, whatever the gate decides.

## retiring

a shared record the configuration no longer declares isn't deleted on the spot, because machines still on the older configuration want it back. it's deleted in two steps:

1. its mark becomes `norn v1 fleet t=<revision> delete`. it keeps serving, and the newer stamp makes older configurations stand down.
2. once the rollout file says the whole fleet runs that revision or newer, the record is deleted. until then, the report lists its delete as held, waiting for the rollout. while the gate holds, it says why instead.

declare it again and it gets its plain mark back. fleet deletes count toward `services.norn.maxDeletes` along with the machine's own.

without a rollout file, norn never deletes a retiring record, since it can't know when every machine has moved on, and the report says so. delete it by hand, in the dashboard, once every machine runs the configuration that dropped it, and not before: a machine still on an older configuration would create it again.

## sharp edges

- **rolling back shared records takes a new commit.** a rollback deploys an older commit, and an older revision never overrides a newer stamp, so its machines hold the shared records as they are. to change them back, revert in a new commit and deploy that.
- **a shared type change waits for the rollout.** turning a shared `A` into a `CNAME` retires the `A`, and the `CNAME` waits beside it, held, until the `A` is deleted once the whole fleet runs the change. the run that deletes the `A` creates the `CNAME` right after. without a rollout file, the `CNAME` waits until you delete the `A` by hand.
