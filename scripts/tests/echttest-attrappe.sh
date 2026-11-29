#!/usr/bin/env bash
set -euo pipefail
command=${0##*/}
state=$NS_TEST_STATE
printf '%s %s\n' "$command" "$*" >> "$state/commands"
case "$command" in
  pveversion) printf 'pve-manager/9.1.4/abcd (running kernel: 6.17.0)\n' ;;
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
      pull)
        [[ $3 == /tmp/bild.png && $4 == */.*.png && ! -e "$state/reboot" ]] || exit 90
        [[ ${NS_TEST_CASE:-} != bild_fehler ]] || exit 1
        cp -- "$state/bild.png" "$4"
        ;;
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
          cat)
            [[ $5 == /sys/fs/cgroup/memory.stat ]] || exit 90
            printf 'file 560988160\nanon 251658240\n'
            [[ ${NS_TEST_CASE:-} != statisch ]] || exit 0
            printf 'kernel 75497472\nslab 35651584\n'
            ;;
          timeout)
            [[ $5 == --kill-after=5s && $7 == sh && $8 == -ec ]] || exit 90
            if [[ $6 == 330s ]]; then
              [[ $9 == *'apt-get install -y -q --no-install-recommends chromium'* ]] || exit 90
              exit 0
            fi
            [[ $6 == 60s &&
               $9 == *'chromium --headless --no-sandbox'* &&
               $9 == *'--screenshot=/tmp/bild.png --window-size=1280,800'* ]] || exit 90
            [[ ${10} == nodvard-bild && ! -e "$state/reboot" ]] || exit 90
            case ${11} in
              http://127.0.0.1:80/admin/|http://127.0.0.1:9080/) ;;
              *) exit 90 ;;
            esac
            printf 'foto %s\n' "${11}" >> "$state/commands"
            ;;
          env)
            if [[ $5 == -u && $6 == COMPOSE_FILE ]]; then
              [[ $7 == docker && $8 == compose && $9 == --project-directory && ${10} == /opt/* \
                && ${11} == -f && ${12} == "${10}/compose.yml" && ${13} == ps && ${14} == -q ]] || exit 90
              printf 'container-1\ncontainer-2\n'
              exit 0
            fi
            [[ $5 == LC_ALL=C ]] || exit 90
            case $6 in
              free) printf 'Mem: 1024 313 600 0 111 711\n' ;;
              df) printf 'Used\n2070M\n' ;;
              *) exit 90 ;;
            esac
            ;;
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
      http://192.0.2.10:9080/|http://192.0.2.20:9080/) printf '200' ;;
      https://192.0.2.10:51515/|https://192.0.2.20:51515/)
        [[ " $* " == *' --insecure '* ]] || exit 90
        printf '401'
        ;;
      *) exit 90 ;;
    esac
    ;;
  timeout)
    if [[ $1 == --kill-after=30s ]]; then
      shift 2
      [[ $1 == bash && -r $2 && -r $NS_LXC_LIB && $NS_CTID == 198 && $NS_DRY_RUN == 0 && $NS_AKTION == installieren ]] || exit 90
      [[ $(umask) == 0022 ]] || exit 90
      if [[ ${NS_TEST_CASE:-} == statisch ]]; then
        [[ $NS_IP == 10.0.0.2/24 && $NS_GATEWAY == 10.0.0.1 && $NS_DNS == 10.0.0.53 ]] || exit 90
      else
        [[ ! -v NS_IP && ! -v NS_GATEWAY && ! -v NS_DNS ]] || exit 90
      fi
      [[ ! -e "$state/ct" ]] || exit 91
      if [[ ${NS_TEST_CASE:-} == fremd ]]; then
        printf 'hostname: anderer-dienst\n' > "$state/ct"
        exit 1
      fi
      printf 'hostname: %s\n' "$NS_HOSTNAME" > "$state/ct"
      [[ ${NS_TEST_CASE:-} != install ]] || exit 124
    elif [[ $1 == --kill-after=5s ]]; then
      [[ $2 == 420s && $3 == bash && $4 == */echttest_bild.sh ]] || exit 90
      [[ ${NS_TEST_CASE:-} != bild_timeout ]] || exit 124
      shift 2
      exec "$@"
    elif [[ $1 == 5s ]]; then
      [[ $2 == bash && $3 == -c && $5 == nodvard-tcp && $7 == 5432 ]] || exit 90
      if [[ -e "$state/reboot" ]]; then
        [[ $6 == 192.0.2.20 && ${NS_TEST_CASE:-} != tcp2 ]]
      else
        [[ $6 == 192.0.2.10 ]]
      fi
    else
      shift
      exec "$@"
    fi
    ;;
  sleep) ;;
  flock) [[ $(umask) == 0077 ]] ;;
  *) exit 90 ;;
esac
