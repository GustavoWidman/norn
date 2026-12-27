# running norn

the mark it leaves, the token it needs, the units it runs as, and how to find out that it's in trouble.

## the mark

the mark is a record's whole comment. it's `norn v1 host=<host>` on a record one machine owns, and `norn v1 fleet t=<revision>` on one [the whole fleet shares](fleet.md). the longest one is 76 bytes, comfortably inside the 100-byte comments of cloudflare's free plan. anything else that starts with `norn ` (a future version's mark, say) is left alone.

workers have no comment, so theirs lives in [the script's tags](workers.md#the-scripts-mark).

## the token

norn needs a cloudflare api token with zone read and dns edit on the zones it manages. with `cloudflare.account` set, it also needs workers scripts write on that account and workers routes write on the zones the fleet's routes and bypasses sit in. the other zones' routes are never read, so the token can leave them out. moving a route to another zone needs both zones until the old route is gone, since norn deletes it from the zone it left. if a zone that does matter answers 403, it counts as unread and [the gate](fleet.md#the-gate) holds. keep the token in a secret (agenix, sops-nix, whatever you like) and point `services.norn.tokenFile` at it. only the path ends up in the nix store.

## the units

on nixos, two units run the same binary:

- `norn.service` runs at boot and whenever a switch changes the machine's records, the mode or the package. the switch waits for it, but it gives up after its deadline (30 seconds by default) and always exits 0, so cloudflare having a bad day never fails a deploy.
- `norn-sweep.timer` runs it again every 5 minutes (`services.norn.interval`) to repair drift and retry whatever didn't apply.

both run as a `norn` system user that only gets the token as a systemd credential, and reads [the rollout file](fleet.md#the-rollout-file), if there is one, where it is. on macos, a single launchd daemon does both jobs.

nothing retries inside a run. a run that hits its deadline gives up, writes down what didn't apply in `/var/lib/norn/status.json`, and leaves it to the next sweep. a missing or empty token file skips the run, which counts as trouble if it keeps happening. that covers a secret not decrypted on this machine yet: the unit still exits 0, so it never holds up a deploy.

## health

a failing norn is quiet by design, since a run never fails a deploy, and it tells no one about it itself. what it does is write down, after every run, one prometheus gauge for node exporter's textfile collector to serve:

```text
# HELP norn_healthy_timestamp_seconds When norn was last known healthy on this machine: the start of its troubled streak, or else the end of its last run.
# TYPE norn_healthy_timestamp_seconds gauge
norn_healthy_timestamp_seconds 1794942959
```

it's the last moment norn was known healthy here, in unix seconds. a converged or held run moves it to when that run finished. a troubled one (failing, blocked or skipped) leaves it at the start of the streak, and a machine that stopped running norn at all leaves it wherever it was. both ways, it gets old, which is the one thing worth alerting on: older than 30 minutes is exactly when `norn status` starts exiting 1.

the module writes it to `norn.prom` in `services.norn.metrics.directory`, which is `/run/norn` on nixos and `/var/run/norn` on macos. the file outlives the units that write it, and anyone can read it, so node exporter only needs pointing at the directory:

```nix
services.prometheus.exporters.node = {
  enable = true;
  extraFlags = [
    "--collector.textfile.directory=${config.services.norn.metrics.directory}"
  ];
};
```

then one rule covers a machine that's troubled and one that went silent:

```yaml
groups:
  - name: norn
    rules:
      - alert: NornUnhealthy
        expr: time() - norn_healthy_timestamp_seconds > 1800
        annotations:
          summary: norn on {{ $labels.instance }} has been troubled or silent for 30 minutes
```

a machine whose node exporter is down takes the series with it, and the rule goes quiet. that's for `up` to alert on, which you want anyway. outside the module, `norn converge --metrics-file <path>` (or `NORN_METRICS_FILE`) writes the gauge wherever you like, and without it norn writes none.

## the other commands

`norn converge` is what the units run, and `norn check` is what the build runs. you shouldn't need either by hand. converge refuses to run for anyone but the owner of its state directory, so `sudo norn converge` on nixos says to `systemctl start norn` instead of leaving behind a lock file the service's own user can't open. on macos the daemon and `sudo` are both root, so there it just runs.
