#!/usr/bin/env bash
set -euo pipefail
command=${0##*/}
state=$NS_TEST_STATE
printf '%s %s\n' "$command" "$*" >> "$state/commands"
case "$command" in
  pvesh)
    [[ "$*" == 'get /cluster/nextid --vmid 198' && ! -e "$state/ct" ]]
    ;;
  pct)
    [[ $2 == 198 ]] || exit 90
    case "$1" in
      config) cat "$state/ct" ;;
      reboot)
        [[ "$*" == 'reboot 198 --timeout 60' ]] || exit 90
        [[ ${NS_TEST_CASE:-} != reboot ]] || exit 1
        touch "$state/reboot"
        ;;
      stop) [[ -e "$state/ct" ]] ;;
      destroy)
        [[ "$*" == 'destroy 198 --purge 1' ]] || exit 90
        [[ ${NS_TEST_CASE:-} != cleanup ]] || exit 1
        rm -- "$state/ct"
        rm -f -- "$state/reboot"
        ;;
      exec)
        [[ $3 == -- ]] || exit 90
        case "$4" in
          ip)
            if [[ -e "$state/reboot" ]]; then
              printf '2: eth0 inet 192.0.2.20/24 scope global eth0\n'
            else
              printf '2: eth0 inet 192.0.2.10/24 scope global eth0\n'
            fi
            ;;
          curl) shift 3; curl "$@" ;;
          *) exit 90 ;;
        esac
        ;;
      *) exit 90 ;;
    esac
    ;;
  curl)
    case "${NS_TEST_CASE:-}" in
      http) printf '503'; exit 0 ;;
      http2) if [[ -e "$state/reboot" ]]; then printf '500'; exit 0; fi ;;
    esac
    case "${!#}" in
      http://192.0.2.10:80/admin/) printf '302' ;;
      http://192.0.2.20:80/admin/) printf '401' ;;
      http://127.0.0.1:9883/) printf '200' ;;
      *) exit 90 ;;
    esac
    ;;
  timeout)
    if [[ $1 == --kill-after=30s ]]; then
      shift 2
      [[ $1 == bash && -r $2 && -r $NS_LXC_LIB && $NS_CTID == 198 && $NS_DRY_RUN == 0 ]] || exit 90
      [[ ! -v NS_IP && ! -v NS_GATEWAY && ! -v NS_DNS ]] || exit 90
      [[ ! -e "$state/ct" ]] || exit 91
      if [[ ${NS_TEST_CASE:-} == fremd ]]; then
        printf 'hostname: anderer-dienst\n' > "$state/ct"
        exit 1
      fi
      printf 'hostname: %s\n' "$NS_HOSTNAME" > "$state/ct"
      [[ ${NS_TEST_CASE:-} != install ]] || exit 124
    else
      shift
      exec "$@"
    fi
    ;;
  sleep|flock) ;;
  *) exit 90 ;;
esac
