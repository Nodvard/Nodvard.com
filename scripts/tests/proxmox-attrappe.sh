#!/usr/bin/env bash
set -euo pipefail

command=${0##*/}
printf '%s %s\n' "$command" "${1:-}" >> "$NS_TEST_LOG"
case "$command" in
  curl)
    case "${!#}" in
      https://nodvard.com/scripts/lib/lxc.sh)
        while [[ $1 != -o ]]; do shift; done
        cp -- "$NS_TEST_LIB" "$2"
        ;;
      https://deb.debian.org/debian/dists/trixie/Release)
        [[ ${NS_TEST_OFFLINE:-0} == 0 ]]
        ;;
      http://127.0.0.1:80/admin/)
        if [[ ${NS_TEST_WARTUNG:-} == dienst_fehler ]]; then printf '503'; else printf '302'; fi
        ;;
      *) exit 90 ;;
    esac
    ;;
  sleep) ;;
  flock) [[ $1 == -n && $2 =~ ^[0-9]+$ ]] ;;
  vzdump) [[ "$*" == '123 --storage backup-test' ]] ;;
  docker)
    printf 'docker %s\n' "$*" >> "$NS_TEST_LOG"
    [[ $1 == compose && $2 == --env-file && $4 == --project-directory && $5 == "$PWD" ]] || exit 90
    shift 5
    set -- compose "$@"
    [[ $1 == compose && $2 == -f ]] || exit 90
    case "$4" in
      config)
        [[ $3 == .nodvard-compose.*.yml && $5 == --images ]] || exit 90
        if [[ $NS_TEST_WARTUNG == digest_fehler ]]; then
          printf 'anderes-image\n'
        else
          sed -n 's/^    image: //p' "$3"
        fi
        ;;
      pull)
        [[ $3 == .nodvard-compose.*.yml ]] || exit 90
        [[ ${NS_TEST_WARTUNG:-} != pull_fehler ]]
        ;;
      up) [[ "$*" == 'compose -f compose.yml up -d --wait --wait-timeout 180' ]] ;;
      *) exit 90 ;;
    esac
    ;;
  timeout)
    [[ $1 == 60s && $2 == bash && $3 == -c ]] || exit 90
    [[ ${NS_TEST_DNS_OFFLINE:-0} == 0 ]] || exit 124
    shift
    exec "$@"
    ;;
  runuser)
    [[ "$*" == '-u _apt -- getent ahostsv4 deb.debian.org' ]] || exit 90
    if [[ ! -e "$NS_TEST_TMP/dns" ]]; then
      touch "$NS_TEST_TMP/dns"
      exit 1
    fi
    ;;
  apt-get)
    [[ $1 == -o && $2 == Acquire::Retries=3 && -e "$NS_TEST_TMP/dns" ]] || exit 90
    printf '%s\n' "$*" >> "$NS_TEST_TMP/apt"
    ;;
  pvesm)
    printf 'Name Type Status Total Used Available\n'
    case "${!#}" in
      vztmpl) printf 'local dir active 1 0 1\n' ;;
      rootdir) printf 'offline dir inactive 1 0 1\nlocal-lvm lvmthin active 1 0 1\n' ;;
      *) exit 90 ;;
    esac
    ;;
  pveam)
    case "$1" in
      available)
        printf 'system debian-13-standard_13.0-2_amd64.tar.zst\n'
        printf 'system debian-13-standard_13.0-10_arm64.tar.zst\n'
        printf 'system debian-13-standard_13.0-10_amd64.tar.zst\n'
        printf 'system debian-13-standard_13.0-9_amd64.tar.zst\n'
        printf 'system debian-12-standard_12.9-1_amd64.tar.zst\n'
        ;;
      list)
        printf 'Volid Size\n'
        if [[ ${NS_TEST_CACHED:-0} == 1 ]]; then
          printf '%s:vztmpl/debian-13-standard_13.0-10_%s.tar.zst 123\n' "$2" "$NS_TEST_ARCH"
        fi
        ;;
      update|download) ;;
      *) exit 90 ;;
    esac
    ;;
  pvesh)
    [[ "$*" == 'get /cluster/nextid --output-format json' ]] || exit 90
    printf '%s\n' "${NS_TEST_NEXT_ID:-\"237\"}"
    ;;
  dpkg)
    [[ "$*" == --print-architecture ]] || exit 90
    printf '%s\n' "$NS_TEST_ARCH"
    ;;
  pct)
    case "$1" in
      status)
        if [[ -n ${NS_TEST_WARTUNG:-} ]]; then
          [[ $2 == 123 && $NS_TEST_WARTUNG != unbekannt ]] || exit 1
          printf 'status: %s\n' "${NS_TEST_STATUS:-running}"
        else
          [[ ${NS_TEST_OCCUPIED:-0} == 1 ]]
        fi
        ;;
      config) printf 'tags: %s\n' "${NS_TEST_TAGS:-kein-nodvard-ct}" ;;
      snapshot)
        [[ "$*" =~ ^snapshot\ 123\ nodvard-[0-9]+-[0-9]+$ ]] || exit 90
        case ${NS_TEST_WARTUNG:-} in
          kein_snapshot) printf 'snapshot feature is not available\n' >&2; exit 1 ;;
          snapshot_fehler) printf 'storage offline\n' >&2; exit 1 ;;
        esac
        ;;
      create)
        [[ ${NS_TEST_CREATE_FAILS:-0} == 0 ]] || exit 1
        printf 'create %s\n' "$(umask)" >> "$NS_TEST_TMP/pct-umask"
        mkdir -p -- "$NS_TEST_TMP/gast-etc"
        : > "$NS_TEST_TMP/gast-etc/hosts"
        : > "$NS_TEST_TMP/gast-etc/hostname"
        ;;
      start)
        printf 'start %s\n' "$(umask)" >> "$NS_TEST_TMP/pct-umask"
        : > "$NS_TEST_TMP/gast-etc/resolv.conf"
        ;;
      stop|destroy) ;;
      exec)
        case "$4" in
          ip)
            [[ "$*" == 'exec 123 -- ip -4 -o addr show dev eth0 scope global' ]] || exit 90
            printf '2: eth0    inet 192.0.2.10/24 scope global eth0\n'
            ;;
          bash)
            if [[ $5 == -c && $7 == nodvard-wartung ]]; then
              printf 'gast %s\n' "${10}" >> "$NS_TEST_LOG"
              code=${6//'cd "/opt/$1"'/'cd "$NS_TEST_TMP/opt/$1"'}
              # Die Docker-Attrappe benötigt die Testvariablen.
              code=${code//'env -i PATH="$PATH" HOME=/root docker compose'/'docker compose'}
              exec bash -c "$code" "${@:7}"
            fi
            [[ "$5" == -c && "$7" == nodvard-install ]] || exit 90
            printf 'install %s\n' "$(umask)" >> "$NS_TEST_TMP/pct-umask"
            printf '%s\n' "$6" > "$NS_TEST_TMP/install"
            printf '%s\n' "$8" > "$NS_TEST_TMP/app"
            printf '%s\n' "$9" > "$NS_TEST_TMP/compose.yml"
            printf '%s\n' "${10}" > "$NS_TEST_TMP/setup"
            printf '%s\n' "${11}" > "$NS_TEST_TMP/address"
            printf '%s\n' "${12}" > "$NS_TEST_TMP/hostname"
            [[ ${NS_TEST_INSTALL_FAILS:-0} == 0 ]]
            ;;
          *) exit 90 ;;
        esac
        ;;
      *) exit 90 ;;
    esac
    ;;
  *) exit 90 ;;
esac
