{ config, lib, ... }:
let
  cfg = config.services.norn;

  # the unit hides these from itself, so a rollout file in one of them would
  # read as missing and hold the fleet's records for good
  homes = [
    "/home/"
    "/root/"
    "/run/user/"
  ];
  rolloutInHome =
    cfg.rollout.file != null && lib.any (home: lib.hasPrefix home cfg.rollout.file) homes;

  command = lib.escapeShellArgs (
    [
      (lib.getExe cfg.package)
      "converge"
    ]
    ++ cfg.arguments
    ++ [
      "--token-file"
      "%d/token"
      "--lock-wait"
      "10s"
    ]
  );

  unit = {
    wants = [ "network-online.target" ];
    after = [ "network-online.target" ];
    serviceConfig = {
      Type = "oneshot";
      ExecStart = command;
      LoadCredential = "token:${cfg.tokenFile}";
      # a missing LoadCredential= source fails the unit, and with it the
      # switch. this blank fallback reaches norn as no token, which skips the
      # run. systemd ignores a SetCredential= with nothing after the colon, so
      # the fallback is one escaped newline
      SetCredential = "token:\\n";

      # a system user rather than DynamicUser=. on nixos a dynamic user's
      # name resolves only through nscd, which a switch can be restarting
      # while it starts these units, and a dynamic user's kept
      # RuntimeDirectory= sits under /run/private, out of node exporter's
      # reach
      User = "norn";
      Group = "norn";
      StateDirectory = "norn";
      StateDirectoryMode = "0700";
      # node exporter reads norn.prom here after the unit is gone
      RuntimeDirectory = lib.removePrefix "/run/" cfg.metrics.directory;
      RuntimeDirectoryMode = "0755";
      RuntimeDirectoryPreserve = true;

      TimeoutStartSec = "${toString (cfg.deadline + 60)}s";

      ProtectSystem = "strict";
      ProtectHome = if rolloutInHome then "read-only" else true;
      PrivateTmp = true;
      PrivateDevices = true;
      NoNewPrivileges = true;
      RemoveIPC = true;
      RestrictSUIDSGID = true;
      CapabilityBoundingSet = "";
      RestrictAddressFamilies = [
        "AF_UNIX"
        "AF_INET"
        "AF_INET6"
      ];
      SystemCallFilter = [ "@system-service" ];
    };
  };
in
{
  config = lib.mkMerge [
    { services.norn.metrics.directory = "/run/norn"; }

    (lib.mkIf cfg.enable {
      users.users.norn = {
        isSystemUser = true;
        group = "norn";
      };
      users.groups.norn = { };

      systemd.services.norn = lib.recursiveUpdate unit {
        description = "Bring Cloudflare in line with this configuration";
        wantedBy = [ "multi-user.target" ];
        restartTriggers = [
          cfg.desired
          cfg.package
        ];
        # switch-to-configuration restarts a changed unit only while it is active,
        # so the unit stays active after it exits to rerun exactly when it changed
        serviceConfig.RemainAfterExit = true;
      };

      systemd.services.norn-sweep = unit // {
        description = "Bring Cloudflare back in line with this configuration";
      };

      systemd.timers.norn-sweep = {
        wantedBy = [ "timers.target" ];
        timerConfig = {
          OnBootSec = "${toString cfg.interval}s";
          OnUnitInactiveSec = "${toString cfg.interval}s";
        };
      };
    })
  ];
}
