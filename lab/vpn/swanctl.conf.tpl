# Routed IKEv2, PSK, tunnel mode. Rendered by entrypoint.sh. LAB ONLY: the PSK comes from lab/vpn/.env.
connections {
  lab {
    version = 2
    local_addrs  = @LOCAL_ADDR@
    remote_addrs = @REMOTE_ADDR@
    local  { auth = psk
             id = @LOCAL_ID@ }
    remote { auth = psk
             id = @REMOTE_ID@ }
    dpd_delay = 5s
    children {
      lab {
        local_ts  = @LOCAL_TS@
        remote_ts = @REMOTE_TS@
        esp_proposals = aes256-sha256-modp2048
        start_action = @START_ACTION@
        dpd_action = @DPD_ACTION@
        close_action = @DPD_ACTION@
      }
    }
    proposals = aes256-sha256-modp2048
  }
}
secrets {
  ike-lab {
    id-1 = @LOCAL_ID@
    id-2 = @REMOTE_ID@
    secret = "@PSK@"
  }
}
