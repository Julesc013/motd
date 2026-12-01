#!/usr/bin/env bash
# WORKSHOP_MOTD_MANAGED_V1
# Interactive Workshop MOTD 2.0.0 — one installed Bash file.
# Derived from EXT IT GmbH's Apache-2.0 MOTD, copyright (c) 2026 EXT IT GmbH.
# Upstream: https://github.com/EXT-IT/motd
# Base: dbeb19c974c09b6c123f85213934988c11119046, motd/10-system-info.sh
# Modified 2026-12-01: inline configuration, SSH-only entry, shared geometry,
# bounded collectors, current sessions and single-observation process rankings.
# The complete Apache-2.0 licence is included at the end of this file.
# Install: sudo bash ./workshop-motd.sh --install
# Preview: bash ./workshop-motd.sh --show

# /etc/profile may source this file in a non-Bash shell. Return before Bash syntax.
if [ -z "${BASH_VERSION-}" ]; then return 0 2>/dev/null || exit 0; fi
if [ "${BASH_SOURCE[0]}" != "$0" ]; then
    case $- in *i*) ;; *) return 0 ;; esac
    [ -n "${SSH_CONNECTION-}" ] && [ -n "${SSH_TTY-}" ] && [ -t 1 ] || return 0
    shopt -q login_shell || return 0
    [ "${_WORKSHOP_MOTD_SESSION-}" != "${SSH_CONNECTION}|${SSH_TTY}" ] || return 0
    export _WORKSHOP_MOTD_SESSION="${SSH_CONNECTION}|${SSH_TTY}"
fi

# A subshell contains all settings/functions, including failure and locale state.
# One Bash fork isolates the login shell; standard utilities remain subprocesses.
(
set +e +u
set +o pipefail
set +f
trap - EXIT ERR DEBUG RETURN
shopt -u failglob nullglob
IFS=$' \t\n'
WM_INPUT_LOCALE=${LC_ALL:-${LC_CTYPE:-${LANG:-C}}}
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C LANG=C

# ── EDITABLE COMPANY DEFAULTS ────────────────────────────────────────────────
COMPANY_NAME='Interactive'
MOTD_SUBTITLE=' | Workshop'
MARGIN=2
MAX_WIDTH=160
COLOR=auto                       # auto, always, never; no background colours
UNICODE=auto                     # auto, always, never; data stays cell-safe ASCII
TOP_COUNT=3
SHOW_KERNEL=true
SHOW_HARDWARE=true
SHOW_NETWORK=true
SHOW_MEMORY=true
SHOW_SWAP=true
SHOW_STORAGE=true
SHOW_SERVICES=true
SHOW_UPDATES=true
SHOW_SESSIONS=true
SHOW_RECENT_LOGINS=true
SHOW_TOP_CPU=true
SHOW_TOP_RAM=true
SHOW_TOP_IO=true
SHOW_SECURITY_DETAIL=false       # bounded fail2ban/Docker detail; --details
WARN_PERCENT=70
CRIT_PERCENT=90
PROBE_TIMEOUT_MS=150
TOTAL_BUDGET_MS=400               # cooperative budget, not a kernel-I/O guarantee
MOTD_FOOTER=''
# EXT-IT's catalogue, extended for workshop services. One batched state query.
# label|unit; alternatives with the same label are deduplicated after discovery.
SERVICE_CANDIDATES=(
 'SSH|ssh.service' 'SSH|sshd.service' 'FTP|vsftpd.service'
 'TFTP|tftpd-hpa.service' 'TFTP|tftp.service' 'RDP|xrdp.service'
 'SMART|smartmontools.service' 'SMART|smartd.service' 'Samba|smbd.service'
 'NFS|nfs-server.service' 'NFS|nfs-kernel-server.service'
 'DNS/PXE|dnsmasq.service' 'DHCP|isc-dhcp-server.service' 'DHCP|kea-dhcp4-server.service'
 'DNS|bind9.service' 'DNS|named.service' 'UFW|ufw.service' 'Firewall|firewalld.service'
 'fail2ban|fail2ban.service' 'Docker|docker.service' 'Containerd|containerd.service'
 'Podman|podman.socket' 'PostgreSQL|postgresql.service' 'MariaDB|mariadb.service'
 'MySQL|mysql.service' 'Redis|redis-server.service' 'MongoDB|mongod.service'
 'InfluxDB|influxdb.service' 'Nginx|nginx.service' 'Apache|apache2.service'
 'Apache|httpd.service' 'Caddy|caddy.service' 'Traefik|traefik.service'
 'HAProxy|haproxy.service' 'CrowdSec|crowdsec.service' 'ClamAV|clamav-daemon.service'
 'Sophos|sophos-spl.service' 'Sophos|sav-protect.service' 'Wazuh|wazuh-agent.service'
 'Wazuh|wazuh-manager.service' 'auditd|auditd.service' 'Salt|salt-minion.service'
 'NetBird|netbird.service' 'Prometheus|prometheus.service' 'Grafana|grafana-server.service'
 'Zabbix|zabbix-agent2.service' 'Zabbix|zabbix-agent.service' 'SNMP|snmpd.service'
 'Keepalived|keepalived.service' 'Postfix|postfix.service' 'Dovecot|dovecot.service'
 'SSSD|sssd.service' 'Veeam|veeamservice.service' 'NinjaOne|ninjarmm-agent.service'
 'Proxmox|pve-cluster.service'
)
# Optional company requirements. Missing required units are displayed explicitly.
REQUIRED_SERVICES=()             # e.g. ('SSH|ssh.service' 'FTP|vsftpd.service')
# ── END COMPANY DEFAULTS ────────────────────────────────────────────────────

WM_VERSION=2.0.0
WM_FIXTURE='' WM_PROFILE=false WM_COLUMNS='' WM_DETAILS=false
WM_PROC=/proc WM_PASSWD=/etc/passwd WM_ROOT=''
WM_PROFILES=() WM_WARNINGS=() WM_SESSION_ROWS=() WM_SERVICE_ROWS=() WM_DISKS=()
WM_DEADLINE_MS=0 WM_BUDGET_EXHAUSTED=false

wm_now_ms() {
    local up whole fraction
    IFS=' ' read -r up _ < /proc/uptime || up=0
    whole=${up%%.*}; fraction=${up#*.}000
    WM_NOW_MS=$((10#${whole:-0} * 1000 + 10#${fraction:0:3}))
}
wm_budget_left() {
    wm_now_ms
    (( WM_NOW_MS < WM_DEADLINE_MS )) && return 0
    WM_BUDGET_EXHAUSTED=true
    return 1
}
wm_stamp() {
    local value=${EPOCHREALTIME:-}
    if [[ $value == *.* ]]; then WM_US=${value/./}; else wm_now_ms; WM_US=$((WM_NOW_MS*1000)); fi
}
wm_stage() {
    local label=$1 before after; shift
    wm_stamp; before=$WM_US
    "$@"
    wm_stamp; after=$WM_US
    WM_PROFILES+=("$label\t$((after-before))")
}
wm_run() {
    local limit=$1 remaining seconds; shift
    WM_OUT='' WM_RC=124
    wm_budget_left || return 124
    remaining=$((WM_DEADLINE_MS-WM_NOW_MS))
    ((limit > remaining)) && limit=$remaining
    command -v timeout >/dev/null 2>&1 && command -v "$1" >/dev/null 2>&1 || { WM_RC=127; return 127; }
    printf -v seconds '%d.%03d' "$((limit/1000))" "$((limit%1000))"
    WM_OUT=$(timeout -k 0.05s "${seconds}s" "$@" 2>/dev/null); WM_RC=$?
    return "$WM_RC"
}
# Treat all observations as data, never printf formats, escapes or shell code.
# ASCII data gives predictable cells without a Unicode-width runtime dependency.
wm_clean() {
    REPLY=${1//[$'\001'-$'\037'$'\177']/ }
    REPLY=${REPLY//[^ -~]/?}
    [[ ${3:-} == keep-pipe ]] || REPLY=${REPLY//|/\/}
    REPLY=${REPLY:0:${2:-1024}}
}
wm_read() {
    WM_OUT=''
    [[ -r $1 && -f $1 ]] || return 1
    WM_OUT=$(<"$1")
}
wm_observe() {
    local name=$1; shift
    if [[ -n $WM_FIXTURE ]]; then wm_read "$WM_FIXTURE/$name"; else wm_run "$PROBE_TIMEOUT_MS" "$@"; fi
}
wm_repeat() {
    printf -v REPLY '%*s' "$2" ''
    REPLY=${REPLY// /$1}
}
wm_fit() {
    local value=$1 width=$2 right=${3:-false}
    ((width<1)) && { REPLY=''; return; }
    if ((${#value}>width)); then
        if ((width>=4)); then value=${value:0:width-3}'...'; else value=${value:0:width}; fi
    fi
    if [[ $right == true ]]; then printf -v REPLY '%*s' "$width" "$value"; else printf -v REPLY '%-*s' "$width" "$value"; fi
}
# Upstream h(): integer unit conversion, extended with explicit IEC units.
wm_human() {
    local n=$1 unit=0 decimal units=(B KiB MiB GiB TiB PiB)
    [[ $n =~ ^[0-9]+$ ]] || { REPLY='?'; return; }
    while ((n>=1048576 && unit<5)); do n=$((n/1024)); ((unit+=1)); done
    if ((n>=1024 && unit<5)); then
        decimal=$(((n%1024)*10/1024)); n=$((n/1024)); ((unit+=1)); REPLY="$n.$decimal ${units[unit]}"
    else REPLY="$n ${units[unit]}"; fi
}
wm_number() {
    local n=$1 scale=$2 q
    [[ $n =~ ^[0-9]+$ ]] || { REPLY='?'; return; }
    q=$((n/scale))
    if ((q<100000)); then printf -v REPLY '%d.%d' "$q" "$(((n%scale)*10/scale))"
    elif ((q<10000000)); then REPLY=$q
    else printf -v REPLY '%.1e' "$q"; REPLY=${REPLY/e+0/e+}; fi
}

wm_capabilities() {
    local rows cols
    if [[ -z $WM_COLUMNS ]]; then
        if [[ -t 1 ]] && wm_run 40 stty size <&1; then read -r rows cols <<< "$WM_OUT"; fi
        WM_COLUMNS=${cols:-${COLUMNS:-80}}
    fi
    [[ $WM_COLUMNS =~ ^[0-9]+$ ]] && ((10#$WM_COLUMNS>=10 && 10#$WM_COLUMNS<=500)) || WM_COLUMNS=80
    WM_COLUMNS=$((10#$WM_COLUMNS)); WM_WIDTH=$WM_COLUMNS
    ((WM_WIDTH>MAX_WIDTH)) && WM_WIDTH=$MAX_WIDTH
    ((WM_WIDTH<60)) && MARGIN=1
    WM_WIDTH=$((WM_WIDTH-MARGIN*2))
    wm_repeat ' ' "$MARGIN"; WM_MARGIN=$REPLY
    WM_COLOUR=false WM_UNICODE=false
    if [[ $COLOR == always ]]; then WM_COLOUR=true
    elif [[ $COLOR == auto && -t 1 && -z ${NO_COLOR:-} ]]; then
        case ${TERM:-dumb} in xterm*|screen*|tmux*|linux|rxvt*|ansi|alacritty|foot*|wezterm) WM_COLOUR=true ;; esac
    fi
    if [[ $UNICODE == always ]]; then WM_UNICODE=true
    elif [[ $UNICODE == auto && ${TERM:-dumb} != dumb ]]; then
        case $WM_INPUT_LOCALE in *[Uu][Tt][Ff]-8*|*[Uu][Tt][Ff]8*) WM_UNICODE=true ;; esac
    fi
    RST='' BLD='' DIM='' RED='' GRN='' YLW='' CYN=''
    if $WM_COLOUR; then RST=$'\e[0m'; BLD=$'\e[1m'; DIM=$'\e[2m'; RED=$'\e[31m'; GRN=$'\e[32m'; YLW=$'\e[33m'; CYN=$'\e[36m'; fi
    H='-' TL='+' TR='+' BL='+' BR='+' V='|' FILL='#' EMPTY='.'
    if $WM_UNICODE; then H='─'; TL='╭'; TR='╮'; BL='╰'; BR='╯'; V='│'; FILL='█'; EMPTY='░'; fi
}

wm_collect_system() {
    local key value rest model='' count=0 up uid name unused
    WM_HOST=unknown WM_OS=unknown WM_KERNEL=unknown WM_USER=${USER:-$EUID}
    WM_TYPE=unknown WM_ARCH=${MACHTYPE%%-*} WM_CPU_MODEL=unknown WM_CORES=0 WM_UPTIME=unknown WM_LOAD='unknown'
    WM_MEM_TOTAL=-1 WM_MEM_AVAILABLE=-1 WM_SWAP_TOTAL=-1 WM_SWAP_FREE=-1
    wm_read "$WM_PROC/sys/kernel/hostname" && WM_HOST=$WM_OUT
    wm_read "$WM_PROC/sys/kernel/osrelease" && WM_KERNEL=$WM_OUT
    local os=/etc/os-release
    [[ -n $WM_FIXTURE ]] && os=$WM_FIXTURE/os-release
    if [[ -r $os ]]; then
        while IFS='=' read -r key value; do
            [[ $key == PRETTY_NAME ]] || continue
            value=${value#\"}; value=${value%\"}; WM_OS=$value; break
        done < "$os"
    fi
    if [[ -r $WM_PASSWD ]]; then
        while IFS=: read -r name unused uid rest; do [[ $uid == "$EUID" ]] && { WM_USER=$name; break; }; done < "$WM_PASSWD"
    fi
    [[ -n $WM_FIXTURE ]] && wm_read "$WM_FIXTURE/user" && WM_USER=$WM_OUT
    [[ -n $WM_FIXTURE ]] && wm_read "$WM_FIXTURE/arch" && WM_ARCH=$WM_OUT
    if [[ -r $WM_PROC/cpuinfo ]]; then
        while IFS=: read -r key value; do
            case $key in processor*) ((count+=1));; 'model name'*|'Hardware'*|'Processor'*) [[ -z $model ]] && model=$value ;; esac
        done < "$WM_PROC/cpuinfo"
    fi
    WM_CORES=$count; model=${model# }; WM_CPU_MODEL=${model:-unknown}
    if wm_read "$WM_PROC/uptime"; then
        read -r up unused <<< "$WM_OUT"; up=${up%%.*}
        [[ $up =~ ^[0-9]+$ ]] && printf -v WM_UPTIME '%dd %02dh %02dm' "$((up/86400))" "$((up%86400/3600))" "$((up%3600/60))"
    fi
    if wm_read "$WM_PROC/loadavg"; then read -r key value rest unused <<< "$WM_OUT"; WM_LOAD="$key, $value, $rest"; fi
    if [[ -r $WM_PROC/meminfo ]]; then
        while IFS=': ' read -r key value rest; do
            [[ $value =~ ^[0-9]+$ ]] || continue
            case $key in MemTotal) WM_MEM_TOTAL=$value ;; MemAvailable) WM_MEM_AVAILABLE=$value ;; SwapTotal) WM_SWAP_TOTAL=$value ;; SwapFree) WM_SWAP_FREE=$value ;; esac
        done < "$WM_PROC/meminfo"
    fi
    if wm_observe virt systemd-detect-virt || [[ ${WM_OUT:-} == none ]]; then
        case $WM_OUT in none) WM_TYPE='Bare metal' ;; kvm|qemu) WM_TYPE='KVM virtual machine' ;; '') ;; *) WM_TYPE=$WM_OUT ;; esac
    fi
    for key in WM_HOST WM_OS WM_KERNEL WM_USER WM_CPU_MODEL WM_TYPE WM_LOAD WM_ARCH; do wm_clean "${!key}" 256; printf -v "$key" '%s' "$REPLY"; done
}
wm_collect_network() {
    WM_IPS='' local_line=''
    local idx interface family addr rest seen='|'
    if wm_observe ip ip -o addr show; then
        while read -r idx interface family addr rest; do
            [[ $family == inet || $family == inet6 ]] || continue
            case $interface in lo|docker*|br-*|veth*|cni*|kube*|flannel*|calico*|weave*) continue ;; esac
            [[ $addr == fe80:* ]] && continue
            addr=${addr%/*}; [[ $seen == *"|$addr|"* ]] && continue
            seen+="$addr|"; wm_clean "$interface $addr" 100
            WM_IPS+="${WM_IPS:+; }$REPLY"
        done <<< "$WM_OUT"
    fi
    [[ -n $WM_IPS ]] || WM_IPS='unavailable or no relevant address'
}
wm_collect_disks() {
    local device type total used available pct mount row rootrow=''; local -a others=()
    WM_DISKS=()
    if ! wm_observe df df -PTk -l; then return; fi
    while read -r device type total used available pct mount; do
        [[ $total =~ ^[0-9]+$ && $used =~ ^[0-9]+$ && $available =~ ^[0-9]+$ ]] || continue
        ((total>0)) || continue
        if [[ $mount != / ]]; then case $type in tmpfs|devtmpfs|squashfs|fuse.lxcfs) continue ;; esac; fi
        wm_clean "$mount" 256; row="$REPLY|$used|$total|$available"
        if [[ $mount == / ]]; then rootrow=$row; else others+=("$row"); fi
    done <<< "$WM_OUT"
    [[ -n $rootrow ]] && WM_DISKS+=("$rootrow")
    WM_DISKS+=("${others[@]}")
}

wm_session_add() {
    local name=$1 tty=$2 stamp=$3 host=$4 key
    [[ -n $name ]] || return
    wm_clean "$name" 64; name=$REPLY; wm_clean "$tty" 32; tty=$REPLY
    wm_clean "$stamp" 64; stamp=$REPLY; wm_clean "$host" 256; host=$REPLY
    key="$name|$tty"
    [[ -n ${WM_SESSION_SEEN[$key]+yes} ]] && return
    WM_SESSION_SEEN[$key]=1
    WM_SESSION_ROWS+=("$name|${tty:--}|${stamp:--}|${host:--}")
}
wm_logind_record() {
    case ${session_class:-user} in user|user-early|user-light|'') ;; *) return ;; esac
    [[ ${session_state:-active} == closing ]] && return
    [[ -n $session_tty ]] || session_tty="session:${session_id:--}"
    wm_session_add "$session_name" "$session_tty" "$session_stamp" "$session_host"
}
wm_collect_sessions() {
    local name tty date time host rest id key value
    local session_name='' session_tty='' session_stamp='' session_host='' session_id='' session_class='' session_state=''
    local -a ids=(); local -A WM_SESSION_SEEN=()
    WM_SESSION_ROWS=(); WM_SESSIONS_NOTE=''; WM_WHO_OK=false WM_LOGIND_OK=false
    if wm_observe who who; then
        WM_WHO_OK=true
        while read -r name tty date time host; do
            [[ -n $tty ]] || continue
            host=${host#(}; host=${host%)}
            wm_session_add "$name" "$tty" "$date $time" "${host:-local}"
        done <<< "$WM_OUT"
    fi
    if [[ -n $WM_FIXTURE ]]; then
        wm_read "$WM_FIXTURE/loginctl" && WM_LOGIND_OK=true
    elif wm_run 80 loginctl list-sessions --no-legend --no-pager; then
        while read -r id rest; do [[ $id =~ ^[a-zA-Z0-9]+$ ]] && ids+=("$id"); done <<< "$WM_OUT"
        if ((${#ids[@]}==0)); then WM_OUT=''; WM_LOGIND_OK=true
        elif wm_run 100 loginctl show-session "${ids[@]}" --no-pager -p Id -p Name -p TTY -p RemoteHost -p Timestamp -p Type -p Class -p State; then WM_LOGIND_OK=true; fi
    fi
    if $WM_LOGIND_OK; then
        while IFS='=' read -r key value; do
            case $key in
                Id) session_id=$value ;; Name) session_name=$value ;; TTY) session_tty=$value ;;
                Timestamp) session_stamp=$value ;; RemoteHost) session_host=${value:-local} ;;
                Class) session_class=$value ;; State) session_state=$value ;;
                '') wm_logind_record; session_name='' session_tty='' session_stamp='' session_host='' session_id='' session_class='' session_state='' ;;
            esac
        done <<< "$WM_OUT"
        wm_logind_record
    fi
    if ! $WM_WHO_OK && ! $WM_LOGIND_OK; then WM_SESSIONS_NOTE='session sources unavailable'
    elif ! $WM_WHO_OK; then WM_SESSIONS_NOTE='logind; who unavailable'
    elif ! $WM_LOGIND_OK; then WM_SESSIONS_NOTE='who; logind unavailable'
    else WM_SESSIONS_NOTE='who + logind'; fi
    # Some minimal OpenSSH hosts have neither utmp nor logind registration.
    # The current authenticated SSH terminal is still directly observable.
    if [[ -z $WM_FIXTURE && -n ${SSH_TTY:-} && -n ${SSH_CONNECTION:-} ]]; then
        local before=${#WM_SESSION_ROWS[@]}
        read -r host rest <<< "$SSH_CONNECTION"
        wm_session_add "$WM_USER" "${SSH_TTY#/dev/}" 'current SSH' "$host"
        ((${#WM_SESSION_ROWS[@]}>before)) && WM_SESSIONS_NOTE+=' + current SSH'
    fi
}
wm_have_unit() {
    local u=$1
    [[ -e /etc/systemd/system/$u || -e /run/systemd/system/$u || -e /usr/lib/systemd/system/$u || -e /lib/systemd/system/$u ]]
}
wm_collect_services() {
    local item label unit key value id='' state='' load='' names='' seen='|' required='|' data query_rc alias
    local -a units=() aliases=(); local -A labels=() states=() loads=()
    WM_SERVICE_ROWS=()
    for item in "${SERVICE_CANDIDATES[@]}" "${REQUIRED_SERVICES[@]}"; do
        label=${item%%|*}; unit=${item#*|}
        labels[$unit]=$label
        if [[ -n $WM_FIXTURE ]] || wm_have_unit "$unit"; then
            [[ $seen == *"|$unit|"* ]] || { units+=("$unit"); seen+="$unit|"; }
        fi
    done
    for item in "${REQUIRED_SERVICES[@]}"; do
        unit=${item#*|}; required+="$unit|"
        [[ $seen == *"|$unit|"* ]] || { units+=("$unit"); seen+="$unit|"; }
    done
    ((${#units[@]})) || { WM_SERVICES_NOTE='no recognised installed units'; return; }
    wm_observe services systemctl show --no-pager -p Id -p Names -p LoadState -p ActiveState -- "${units[@]}"; query_rc=$?
    if ((query_rc>1)) || [[ -z $WM_OUT ]]; then WM_SERVICES_NOTE='service state unavailable'; return; fi
    data=$WM_OUT$'\n\n'
    while IFS='=' read -r key value; do
        case $key in Id) id=$value ;; Names) names=$value ;; ActiveState) state=$value ;; LoadState) load=$value ;;
            '') if [[ -n $id ]]; then
                    read -r -a aliases <<< "$names"
                    for alias in "$id" "${aliases[@]}"; do states[$alias]=${state:-unknown}; loads[$alias]=${load:-unknown}; done
                fi
                id='' state='' load='' names='' ;;
        esac
    done <<< "$data"
    seen='|'
    for unit in "${units[@]}"; do
        label=${labels[$unit]}; load=${loads[$unit]:-unknown}; state=${states[$unit]:-unknown}
        [[ -n $WM_FIXTURE && $load == unknown && $required != *"|$unit|"* ]] && continue
        [[ $load == not-found && $required != *"|$unit|"* ]] && continue
        [[ $seen == *"|$label|"* ]] && continue; seen+="$label|"
        [[ $load == not-found ]] && state=missing
        [[ $load == masked ]] && state=masked
        wm_clean "$label" 24; WM_SERVICE_ROWS+=("$REPLY|$state")
    done
    WM_SERVICES_NOTE=''
}
wm_collect_history_updates() {
    local file=/var/lib/update-notifier/updates-available line value all='' security=''
    WM_UPDATES='unknown (no readable local cache)' WM_REBOOT=false WM_HISTORY=() WM_SECURITY=()
    [[ -n $WM_FIXTURE ]] && file=$WM_FIXTURE/updates
    if $SHOW_UPDATES && [[ -r $file ]]; then
        while IFS= read -r line; do
            if [[ $line =~ ^[[:space:]]*([0-9]+)[[:space:]] ]]; then
                value=${BASH_REMATCH[1]}
                if [[ -z $all ]]; then all=$value; else security=$value; break; fi
            fi
        done < "$file"
        [[ -n $all ]] && WM_UPDATES="$all available${security:+ ($security security)}; local cache"
    fi
    if [[ -n $WM_FIXTURE ]]; then [[ -f $WM_FIXTURE/reboot-required ]] && WM_REBOOT=true
    else [[ -f /run/reboot-required ]] && WM_REBOOT=true; fi
    if $SHOW_RECENT_LOGINS && [[ -n $WM_USER ]] && wm_observe last last -w -n 12 -- "$WM_USER"; then
        while IFS= read -r line; do
            case $line in ''|wtmp*|reboot*|shutdown*|runlevel*|*'still logged in'*) continue ;; esac
            wm_clean "$line" 256; WM_HISTORY+=("$REPLY"); ((${#WM_HISTORY[@]}>=3)) && break
        done <<< "$WM_OUT"
    fi
    if $SHOW_SECURITY_DETAIL; then
        if command -v fail2ban-client >/dev/null 2>&1; then
            if wm_run 100 fail2ban-client status; then
                while IFS= read -r line; do [[ $line == *'Jail list:'* ]] && { wm_clean "${line#*Jail list:}"; WM_SECURITY+=("fail2ban jails:$REPLY"); }; done <<< "$WM_OUT"
            else WM_SECURITY+=('fail2ban detail unavailable (permission, timeout or daemon)'); fi
        fi
        if command -v docker >/dev/null 2>&1; then
            if wm_run 100 docker ps -a --format '{{.State}}'; then
                local running=0 total=0
                while read -r line; do [[ -n $line ]] || continue; ((total+=1)); [[ $line == running ]] && ((running+=1)); done <<< "$WM_OUT"
                WM_SECURITY+=("Docker: $running running / $total containers")
            else WM_SECURITY+=('Docker detail unavailable (permission, timeout or daemon)'); fi
        fi
    fi
}

# BEGIN PROCESS COLLECTOR
# Process leaders: a single ps observation and lifetime storage accounting.
# Original additions to EXT-IT MOTD; no sampling pause, daemon, cache or sudo.
# CPU values are tenths of one-logical-CPU percent; RAM is KiB; I/O is B/s.
# Parent helpers: wm_clean TEXT [LIMIT] -> REPLY; wm_budget_left -> status;
# wm_run LIMIT_MS COMMAND... -> WM_OUT, WM_RC and exit status.

wm_proc_uint() {
    # Guard arithmetic against malformed proc fixtures and signed overflow.
    [[ $1 != *[!0-9]* && -n $1 && ${#1} -le 19 ]] || return 1
    [[ ${#1} -lt 19 || $1 < 9223372036854775808 ]]
}

wm_proc_stat() {
    local raw='' tail
    local -a fields=()
    { IFS= read -r -d '' raw < "$1"; } 2>/dev/null || [[ -n $raw ]] || return 1
    [[ ${raw%% *} == "$2" && $raw == *' ('* && $raw == *') '* ]] || return 1
    tail=${raw##*) }
    IFS=' ' read -r -a fields <<< "$tail"
    [[ ${#fields[@]} -ge 20 ]] && wm_proc_uint "${fields[19]}" || return 1
    WM_STAT_START=$((10#${fields[19]}))
    WM_STAT_NAME=${raw#* (}
    WM_STAT_NAME=${WM_STAT_NAME%") $tail"}
}

wm_proc_rate() {
    # q/r division avoids overflowing bytes * 100 for large lifetime counters.
    local bytes=$1 age=$2 q r
    q=$((bytes / age)); r=$(((bytes % age) * 100 / age))
    (( q <= (9223372036854775807 - r) / 100 )) || return 1
    REPLY=$((q * 100 + r))
}

wm_proc_rank() {
    # Three tiny sorted lists: linear scan, no full-table sort or subprocess.
    local offset=$1 score=$2 row=$3 pid=$4 i j
    for ((i=offset; i<offset+_wm_top_n; i++)); do
        if [[ -z ${_wm_scores[i]+set} ]] || (( score > _wm_scores[i] || (score == _wm_scores[i] && pid < _wm_ids[i]) )); then
            for ((j=offset+_wm_top_n-1; j>i; j--)); do
                if [[ -n ${_wm_scores[j-1]+set} ]]; then
                    _wm_scores[j]=${_wm_scores[j-1]}; _wm_rows[j]=${_wm_rows[j-1]}; _wm_ids[j]=${_wm_ids[j-1]}
                fi
            done
            _wm_scores[i]=$score; _wm_rows[i]=$row; _wm_ids[i]=$pid
            return 0
        fi
    done
    return 0
}

wm_collect_processes() {
    local proc=${1:-/proc} passwd=${2:-/etc/passwd} ps_fixture=${3:-} hz=${4:-}
    local name x uid rest ps_text='' pid cpu rss etimes comm owner cpu_whole cpu_frac cpu10
    local uptime='' sec fraction up_cs=0 before after start_cs age read_bytes write_bytes key value effective
    local read_rate write_rate total_rate i status=0
    local _wm_top_n=${TOP_COUNT:-3}
    local -a _wm_scores=() _wm_rows=() _wm_ids=()
    local -A users=()
    WM_TOP_CPU=(); WM_TOP_RAM=(); WM_TOP_IO=()
    WM_PROC_COUNT=0; WM_IO_READABLE=0; WM_IO_DENIED=0; WM_IO_RACED=0
    WM_IO_INVALID=0; WM_PROC_PARTIAL=0; WM_PROCESS_NOTE=''; WM_PROCESS_SOURCE_OK=0
    [[ $_wm_top_n =~ ^[1-9][0-9]?$ ]] || _wm_top_n=3
    (( _wm_top_n <= 10 )) || _wm_top_n=10
    if [[ -r $passwd ]]; then
        while IFS=: read -r name x uid rest; do
            [[ $uid =~ ^[0-9]{1,10}$ && -n $name ]] || continue
            [[ -n ${users[$uid]+set} ]] && continue
            wm_clean "$name" 32; users[$uid]=$REPLY
        done < "$passwd"
    fi
    if [[ -n $ps_fixture ]]; then
        if [[ ! -r $ps_fixture ]]; then WM_PROCESS_NOTE='Process snapshot unavailable'; return 0; fi
        IFS= read -r -d '' ps_text < "$ps_fixture" || :
    else
        wm_budget_left || { WM_PROC_PARTIAL=1; WM_PROCESS_NOTE='Process collection skipped: time budget'; return 0; }
        # ps supplies CPU/RSS for the whole host in one observation. uid is
        # numeric so an unavailable directory service cannot delay login.
        if wm_run 150 ps -e -o pid=,uid=,pcpu=,rss=,etimes=,comm=; then
            ps_text=$WM_OUT
        else
            WM_PROCESS_NOTE='Process snapshot unavailable'; return 0
        fi
    fi
    WM_PROCESS_SOURCE_OK=1
    if [[ ${SHOW_TOP_IO:-true} == true && -z $hz ]]; then if wm_run 20 getconf CLK_TCK; then hz=$WM_OUT; else hz=''; fi; fi
    if [[ $hz =~ ^[0-9]{1,7}$ ]]; then hz=$((10#$hz)); else hz=0; fi
    (( hz > 0 && hz <= 1000000 )) || hz=0
    while read -r pid uid cpu rss etimes comm; do
        [[ $pid =~ ^[0-9]{1,10}$ && $uid =~ ^[0-9]{1,10}$ && $cpu =~ ^[0-9]{1,9}(\.[0-9])?$ ]] || continue
        wm_proc_uint "$rss" || continue
        [[ $pid == "$$" || $pid == "$BASHPID" ]] && continue
        # Helpers such as this observation's ps/timeout may already have exited.
        # Exclude vanished PIDs without hiding unrelated commands with that name.
        if [[ ! -d $proc/$pid ]]; then ((WM_IO_RACED+=1)); continue; fi
        # Every metric reads already-bounded text. Names never become code,
        # printf formats, terminal escapes or pipe-separated record fields.
        pid=$((10#$pid)); rss=$((10#$rss)); cpu_whole=${cpu%%.*}; cpu_frac=${cpu#*.}
        [[ $cpu == *.* ]] || cpu_frac=0
        cpu10=$((10#$cpu_whole * 10 + 10#$cpu_frac))
        owner=${users[$uid]:-$uid}
        wm_clean "$comm" 64; comm=$REPLY
        ((WM_PROC_COUNT+=1))
        wm_proc_rank 0 "$cpu10" "$pid|$owner|$cpu10|$comm" "$pid"
        wm_proc_rank "$_wm_top_n" "$rss" "$pid|$owner|$rss|$comm" "$pid"
        [[ ${SHOW_TOP_IO:-true} == true ]] || continue
        # Check the budget for each I/O record. CPU/RAM enumeration can still
        # finish from the already-captured ps text if the I/O budget runs out.
        if (( WM_PROC_PARTIAL )) || ! wm_budget_left; then WM_PROC_PARTIAL=1; continue; fi
        if (( hz == 0 )); then ((WM_IO_INVALID+=1)); continue; fi
        if ! wm_proc_stat "$proc/$pid/stat" "$pid"; then ((WM_IO_RACED+=1)); continue; fi
        before=$WM_STAT_START
        # Reread status and the name for I/O: the PID may have been reused
        # since ps ran. Never attach old ps metadata to a new process's I/O.
        effective='?'
        if [[ -r $proc/$pid/status ]]; then
            while read -r key value x rest; do
                if [[ $key == Uid: ]]; then [[ $x =~ ^[0-9]{1,10}$ ]] && effective=$x; break; fi
            done < "$proc/$pid/status" 2>/dev/null
        fi
        read_bytes=''; write_bytes=''
        if [[ ! -r $proc/$pid/io ]]; then
            [[ -d $proc/$pid ]] && ((WM_IO_DENIED+=1)) || ((WM_IO_RACED+=1))
            continue
        fi
        status=0
        { while read -r key value rest; do
            case $key in read_bytes:) read_bytes=$value ;; write_bytes:) write_bytes=$value ;; esac
        done < "$proc/$pid/io"; } 2>/dev/null || status=$?
        if (( status )) || [[ -z $read_bytes || -z $write_bytes ]]; then
            [[ -d $proc/$pid ]] && ((WM_IO_DENIED+=1)) || ((WM_IO_RACED+=1))
            continue
        fi
        if ! wm_proc_stat "$proc/$pid/stat" "$pid" || [[ $WM_STAT_START != "$before" ]]; then ((WM_IO_RACED+=1)); continue; fi
        after=$WM_STAT_START
        if ! wm_proc_uint "$read_bytes" || ! wm_proc_uint "$write_bytes"; then ((WM_IO_INVALID+=1)); continue; fi
        # Age is read adjacent to each I/O observation, not once before scanning
        # all PIDs. Otherwise a young job late in a long scan could be overstated.
        up_cs=0
        { IFS=' ' read -r uptime rest < "$proc/uptime"; } 2>/dev/null || uptime=''
        if [[ $uptime =~ ^([0-9]{1,12})\.([0-9]+)$ ]]; then
            sec=${BASH_REMATCH[1]}; fraction=${BASH_REMATCH[2]}00; fraction=${fraction:0:2}
            up_cs=$((10#$sec * 100 + 10#$fraction))
        fi
        # The kernel reports uptime to centiseconds. Do not invent a 1-second
        # age for new jobs; insufficient resolution is explicit unknown data.
        (( up_cs > 0 && after / hz <= up_cs / 100 )) || { ((WM_IO_INVALID+=1)); continue; }
        start_cs=$((after / hz * 100 + (after % hz) * 100 / hz))
        age=$((up_cs - start_cs))
        (( age > 0 )) || { ((WM_IO_INVALID+=1)); continue; }
        read_bytes=$((10#$read_bytes)); write_bytes=$((10#$write_bytes))
        wm_proc_rate "$read_bytes" "$age" || { ((WM_IO_INVALID+=1)); continue; }; read_rate=$REPLY
        wm_proc_rate "$write_bytes" "$age" || { ((WM_IO_INVALID+=1)); continue; }; write_rate=$REPLY
        (( read_rate <= 9223372036854775807 - write_rate )) || { ((WM_IO_INVALID+=1)); continue; }
        total_rate=$((read_rate + write_rate)); owner=${users[$effective]:-$effective}
        wm_clean "$WM_STAT_NAME" 64; comm=$REPLY
        ((WM_IO_READABLE+=1))
        wm_proc_rank "$((_wm_top_n * 2))" "$total_rate" "$pid|$owner|$read_rate|$write_rate|$total_rate|$comm" "$pid"
    done <<< "$ps_text"
    for ((i=0; i<_wm_top_n; i++)); do
        [[ -n ${_wm_rows[i]+set} ]] && WM_TOP_CPU+=("${_wm_rows[i]}")
        [[ -n ${_wm_rows[i+_wm_top_n]+set} ]] && WM_TOP_RAM+=("${_wm_rows[i+_wm_top_n]}")
        [[ -n ${_wm_rows[i+_wm_top_n*2]+set} ]] && WM_TOP_IO+=("${_wm_rows[i+_wm_top_n*2]}")
    done
    WM_PROCESS_NOTE="CPU/I/O: lifetime avg; I/O coverage $WM_IO_READABLE/$WM_PROC_COUNT"
    [[ ${SHOW_TOP_IO:-true} == true ]] || WM_PROCESS_NOTE='CPU: lifetime avg; RAM: current RSS'
    (( WM_PROC_PARTIAL )) && WM_PROCESS_NOTE+='; time budget reached'
    (( WM_IO_DENIED )) && WM_PROCESS_NOTE+="; $WM_IO_DENIED unreadable"
    (( WM_IO_INVALID )) && WM_PROCESS_NOTE+="; $WM_IO_INVALID unavailable"
    return 0
}

# END PROCESS COLLECTOR
# BEGIN MANAGEMENT
# Explicit management only; never reached from automatic login execution.
wm_install() (
    set -eu
    local self=$1 target=/etc/profile.d/workshop-motd.sh state=/var/backups/motd-workshop
    local path digest receipt backup='' staged='' have_old=false
    local -a retire=() extension=(/usr/local/lib/motd-workshop/workshop_metrics.py
        /usr/local/lib/motd-workshop/workshop_display.py /usr/local/bin/motd-workshop
        /etc/systemd/system/motd-workshop.service /etc/systemd/system/motd-workshop.timer)
    (( EUID == 0 )) || { printf 'Install with: sudo bash %q --install\n' "$self" >&2; exit 1; }
    [[ -f $self && ! -L $target ]] || { printf 'Refusing a missing source or symlink target.\n' >&2; exit 1; }
    /bin/bash -n "$self" || exit 1
    if [[ -e $target ]]; then
        [[ -f $target && $(stat -c %u "$target") == 0 ]] &&
            grep -qx '# WORKSHOP_MOTD_MANAGED_V1' "$target" || {
                printf 'Refusing foreign target: %s\n' "$target" >&2; exit 1;
            }
    fi
    # Validate every old active path before changing anything. These are the
    # exact files delivered in the earlier EXT-IT compact/verbose packages.
    for path in /etc/update-motd.d/10-system-info /etc/profile.d/zz-motd.sh; do
        [[ ! -e $path && ! -L $path ]] && continue
        [[ -f $path && ! -L $path && $(stat -c %u "$path") == 0 ]] || {
            printf 'Refusing changed legacy path: %s\n' "$path" >&2; exit 1;
        }
        digest=$(sha256sum "$path"); digest=${digest%% *}
        case "$path:$digest" in
            /etc/update-motd.d/10-system-info:0a70f9316b067d280d0b18613d2c15c7dd34b3962e9774e4204f6f99086e821f|\
            /etc/profile.d/zz-motd.sh:c396fecec703d89755e99228dc23059a2018397f4b8d290d6e7d696edcb10970|\
            /etc/profile.d/zz-motd.sh:56f279d241ac6916c46e8e616c005b38534a7a5afe05a8e207db0883421514ba) retire+=("$path"); have_old=true ;;
            *) printf 'Legacy file differs from the reviewed installation: %s\n' "$path" >&2; exit 1 ;;
        esac
    done
    if [[ -e $state/state || -L $state ]]; then
        [[ ! -L $state && -f $state/state && ! -L $state/state &&
            $(stat -c %u "$state/state") == 0 && $(<"$state/state") == motd-workshop-v1 ]] || {
            printf 'Unrecognised legacy ownership record.\n' >&2; exit 1;
        }
        have_old=true
        for path in "${extension[@]}"; do
            [[ ! -e $path && ! -L $path ]] && continue
            receipt=$state/owned-${path##*/}.sha256
            [[ -f $path && ! -L $path && $(stat -c %u "$path") == 0 &&
                -f $receipt && ! -L $receipt && $(stat -c %u "$receipt") == 0 ]] || {
                printf 'Refusing changed legacy extension path: %s\n' "$path" >&2; exit 1;
            }
            digest=$(sha256sum "$path"); digest=${digest%% *}
            [[ $digest == "$(<"$receipt")" ]] || {
                printf 'Legacy extension was edited: %s\n' "$path" >&2; exit 1;
            }
            retire+=("$path")
        done
        path=/run/motd-workshop/snapshot.json
        if [[ -e $path || -L $path ]]; then
            [[ -f $path && ! -L $path && $(stat -c %u "$path") == 0 ]] || {
                printf 'Refusing changed legacy snapshot path.\n' >&2; exit 1;
            }
            retire+=("$path")
        fi
    else
        for path in "${extension[@]}"; do
            [[ ! -e $path && ! -L $path ]] || {
                printf 'Legacy extension exists without ownership receipts: %s\n' "$path" >&2; exit 1;
            }
        done
    fi
    if $have_old && [[ -f /etc/motd.conf && ! -L /etc/motd.conf && $(stat -c %u /etc/motd.conf) == 0 ]]; then
        digest=$(sha256sum /etc/motd.conf); digest=${digest%% *}
        case "$digest" in
            a131c22a0045f44eb8f96a26400494e4e377f39c3defc3c9e4be8867371743a5|\
            b094be7647f04cb36a51c8a22927e9d8182736a374d35c19768aa6978b0ab001) retire+=(/etc/motd.conf) ;;
            *) printf 'Keeping customised /etc/motd.conf; the new script does not read it.\n' ;;
        esac
    fi
    [[ ! -L /etc/profile.d && ! -L /var/backups/workshop-motd ]] || {
        printf 'Refusing symlink management directory.\n' >&2; exit 1;
    }
    install -d -o root -g root -m 0755 /etc/profile.d || exit 1
    staged=$(mktemp /etc/profile.d/.workshop-motd.XXXXXXXX) || exit 1
    trap '[[ -z $staged ]] || rm -f -- "$staged"' EXIT
    install -o root -g root -m 0644 "$self" "$staged" || exit 1
    /bin/bash -n "$staged" || exit 1
    if (( ${#retire[@]} )); then
        install -d -o root -g root -m 0700 /var/backups/workshop-motd || exit 1
        backup=$(mktemp -d /var/backups/workshop-motd/migration-XXXXXXXX) || exit 1
        for path in "${retire[@]}"; do
            install -d -m 0700 "$backup${path%/*}" || exit 1
            cp -p -- "$path" "$backup$path" || exit 1
            printf '%s\n' "$path" >> "$backup/paths.txt" || exit 1
        done
        printf '%s\n' 'Original files are stored under their absolute-path hierarchy.' \
            'Remove the new workshop-motd.sh first if restoring these files.' \
            'Restore with cp -a from this tree, then systemctl daemon-reload and' \
            'enable --now motd-workshop.timer if the old verbose extension is wanted.' \
            'Original upstream backups and default Ubuntu snippet modes were preserved.' > "$backup/README.txt" || exit 1
        if [[ -f /etc/systemd/system/motd-workshop.timer && -d /run/systemd/system ]]; then
            timeout 10 systemctl stop motd-workshop.timer motd-workshop.service || exit 1
            timeout 10 systemctl disable motd-workshop.timer || exit 1
        fi
    fi
    # Publish only a syntax-checked complete file; no partial script is sourced.
    mv -fT -- "$staged" "$target" || exit 1; staged=''
    for path in "${retire[@]}"; do rm -f -- "$path" || exit 1; done
    if [[ -n $backup ]]; then
        rmdir /usr/local/lib/motd-workshop /run/motd-workshop 2>/dev/null || true
        if [[ -d /run/systemd/system ]]; then timeout 10 systemctl daemon-reload || exit 1; fi
        if [[ -f $state/state ]]; then mv -f -- "$state/state" "$state/migrated.state" || exit 1; fi
        printf 'Previous managed MOTD retired; backup: %s\n' "$backup"
    fi
    printf 'Installed %s (root:root, 0644). Open a new interactive SSH login.\n' "$target"
)

wm_uninstall() (
    set -eu
    local target=/etc/profile.d/workshop-motd.sh
    (( EUID == 0 )) || { printf 'Run: sudo bash %s --uninstall\n' "$target" >&2; exit 1; }
    [[ -e $target || -L $target ]] || { printf 'Already absent: %s\n' "$target"; exit 0; }
    [[ -f $target && ! -L $target && $(stat -c %u "$target") == 0 ]] &&
        grep -qx '# WORKSHOP_MOTD_MANAGED_V1' "$target" || {
            printf 'Refusing foreign or changed target: %s\n' "$target" >&2; exit 1;
        }
    rm -f -- "$target" || exit 1
    printf 'Removed %s. Existing notices and migration backups retained.\n' "$target"
)

# END MANAGEMENT

# ── One renderer: every section uses the same margin and cell width. ─────────
wm_line() {
    local text=$1 colour=${2:-} piece consumed candidate
    while ((${#text}>WM_WIDTH)); do
        piece=${text:0:WM_WIDTH}; consumed=$WM_WIDTH
        if [[ $piece == *' '* ]]; then
            candidate=${piece% *}
            if ((${#candidate}>=WM_WIDTH/3)); then piece=$candidate; consumed=$((${#piece}+1)); fi
        fi
        printf '%s%s%s%s\n' "$WM_MARGIN" "$colour" "$piece" "$RST"
        text=${text:consumed}
    done
    printf '%s%s%s%s\n' "$WM_MARGIN" "$colour" "$text" "$RST"
}
wm_kv() { local text; printf -v text '%-12s %s' "$1:" "$2"; wm_line "$text"; }
wm_section() {
    local prefix="--- $1 " width=${2:-$WM_WIDTH} line
    printf '\n'
    # Titles are ASCII; replacing the leading dashes preserves terminal cells.
    ((${#prefix}>width)) && prefix=${prefix:0:width}
    wm_repeat "$H" "$((width-${#prefix}))"; line=$REPLY
    printf '%s%s%s%s%s\n' "$WM_MARGIN" "$CYN" "${prefix/---/$H$H$H}" "$line" "$RST"
}
wm_header() {
    local title inner left right border
    wm_clean "$COMPANY_NAME$MOTD_SUBTITLE" 256 keep-pipe; inner=$((WM_WIDTH-2)); wm_fit "$REPLY" "$inner"; title=$REPLY
    # Centre the unclipped title rather than the already right-padded version.
    title=${title%"${title##*[! ]}"}; left=$(((inner-${#title})/2)); right=$((inner-${#title}-left))
    wm_repeat "$H" "$inner"; border=$REPLY
    printf '%s%s%s%s%s%s\n' "$WM_MARGIN" "$CYN" "$TL" "$border" "$TR" "$RST"
    printf '%s%s%s%*s%s%s%*s%s%s\n' "$WM_MARGIN" "$CYN" "$V" "$left" '' "$BLD" "$title" "$right" '' "$V" "$RST"
    printf '%s%s%s%s%s%s\n' "$WM_MARGIN" "$CYN" "$BL" "$border" "$BR" "$RST"
}
wm_resource() {
    local label=$1 used=$2 total=$3 pct=0 colour=$GRN left bar_width full empty a b
    if ((total<=0 || used<0)); then wm_kv "$label" 'unavailable'; return; fi
    ((used>total)) && used=$total
    pct=$((used*100/total)); ((pct>=WARN_PERCENT)) && colour=$YLW; ((pct>=CRIT_PERCENT)) && colour=$RED
    wm_human "$((used*1024))"; a=$REPLY; wm_human "$((total*1024))"; b=$REPLY
    if ((WM_WIDTH<56)); then wm_line "$label: $a / $b ($pct%)"; return; fi
    # A clipped mount path can make different workshop disks look identical.
    # Preserve its complete label on a preceding line, then align the values.
    if ((${#label}>12)); then wm_line "$label"; label=''; fi
    wm_fit "$label" 12; left=$REPLY; wm_fit "$a / $b" 25; left+=" $REPLY "
    bar_width=$((WM_WIDTH-44)); full=$((pct*bar_width/100)); empty=$((bar_width-full))
    wm_repeat "$FILL" "$full"; a=$REPLY; wm_repeat "$EMPTY" "$empty"; b=$REPLY
    printf '%s%s%s%s%s%s%s%3d%%%s\n' "$WM_MARGIN" "$left" "$colour" "$a" "$DIM" "$b" "$RST " "$pct" "$RST"
}
wm_render_services() {
    local row label state token text='' colour
    wm_section Services
    if ((${#WM_SERVICE_ROWS[@]}==0)); then wm_line "${WM_SERVICES_NOTE:-no recognised services}" "$DIM"; fi
    # Each token names its state, so meaning survives colour removal.
    local used=0
    ((${#WM_SERVICE_ROWS[@]})) && printf '%s' "$WM_MARGIN"
    for row in "${WM_SERVICE_ROWS[@]}"; do
        IFS='|' read -r label state <<< "$row"
        case $state in active) token="$label:up"; colour=$GRN ;; failed|missing) token="$label:$state"; colour=$RED ;; *) token="$label:$state"; colour=$YLW ;; esac
        wm_fit "$token" "$WM_WIDTH"; token=${REPLY%"${REPLY##*[! ]}"}
        if ((used && used+2+${#token}>WM_WIDTH)); then printf '\n%s' "$WM_MARGIN"; used=0; fi
        ((used)) && { printf '  '; ((used+=2)); }
        printf '%s%s%s' "$colour" "$token" "$RST"; ((used+=${#token}))
    done
    ((${#WM_SERVICE_ROWS[@]})) && printf '\n'
    $SHOW_UPDATES && wm_kv Updates "$WM_UPDATES"
    $WM_REBOOT && wm_line '! System reboot required' "$YLW"
    for row in "${WM_SECURITY[@]}"; do wm_line "$row"; done
}
wm_process_row() {
    local row=$1 type=$2 width=$3 pid owner amount command value left part
    IFS='|' read -r pid owner amount command <<< "$row"
    if [[ $type == cpu ]]; then wm_number "$amount" 10; else wm_number "$amount" 1024; fi; value=$REPLY
    wm_fit "$pid" 7 true; left=$REPLY; wm_fit "$owner" 8; left+=" $REPLY"; wm_fit "$value" 7 true; left+=" $REPLY"
    wm_fit "$command" "$((width-25))"; REPLY="$left $REPLY"
}
wm_render_processes() {
    local row c r i left right lw rw heading cols pid owner readrate writerate total command a b sum text
    if $SHOW_TOP_CPU || $SHOW_TOP_RAM; then
        if ((WM_WIDTH>=76)) && $SHOW_TOP_CPU && $SHOW_TOP_RAM; then
            lw=$(((WM_WIDTH-2)/2)); rw=$((WM_WIDTH-lw-2))
            printf '\n'
            wm_panel_title 'CPU % (lifetime avg)' "$lw"; left=$REPLY
            wm_panel_title 'RAM (RSS MiB)' "$rw"; right=$REPLY
            printf '%s%s%s  %s%s\n' "$WM_MARGIN" "$CYN" "$left" "$right" "$RST"
            wm_fit '    PID USER        CPU% COMMAND' "$lw"; left=$REPLY; wm_fit '    PID USER         MiB COMMAND' "$rw"
            printf '%s%s%s  %s%s\n' "$WM_MARGIN" "$DIM" "$left" "$REPLY" "$RST"
            for ((i=0;i<TOP_COUNT;i++)); do
                c=${WM_TOP_CPU[i]:-}; r=${WM_TOP_RAM[i]:-}
                if [[ -n $c ]]; then wm_process_row "$c" cpu "$lw"; else wm_fit '-' "$lw"; fi; left=$REPLY
                if [[ -n $r ]]; then wm_process_row "$r" ram "$rw"; else wm_fit '-' "$rw"; fi
                printf '%s%s  %s\n' "$WM_MARGIN" "$left" "$REPLY"
            done
        else
            if $SHOW_TOP_CPU; then wm_section 'Top CPU % (lifetime avg)'; for row in "${WM_TOP_CPU[@]}"; do wm_render_process_linear "$row" cpu; done; fi
            if $SHOW_TOP_RAM; then wm_section 'Top RAM (RSS MiB)'; for row in "${WM_TOP_RAM[@]}"; do wm_render_process_linear "$row" ram; done; fi
        fi
    fi
    if $SHOW_TOP_IO; then
        wm_section 'Top disk I/O (lifetime avg MiB/s)'
        if ((WM_WIDTH>=66)); then
            wm_line '    PID USER        READ/s   WRITE/s     R+W/s COMMAND' "$DIM"
            for row in "${WM_TOP_IO[@]}"; do
                IFS='|' read -r pid owner readrate writerate total command <<< "$row"
                wm_number "$readrate" 1048576; a=$REPLY; wm_number "$writerate" 1048576; b=$REPLY; wm_number "$total" 1048576; sum=$REPLY
                wm_fit "$pid" 7 true; text=$REPLY; wm_fit "$owner" 8; text+=" $REPLY"
                for cols in "$a" "$b" "$sum"; do wm_fit "$cols" 9 true; text+=" $REPLY"; done
                wm_fit "$command" "$((WM_WIDTH-47))"; text+=" $REPLY"; wm_line "$text"
            done
        else
            for row in "${WM_TOP_IO[@]}"; do
                IFS='|' read -r pid owner readrate writerate total command <<< "$row"
                wm_number "$readrate" 1048576; a=$REPLY; wm_number "$writerate" 1048576; b=$REPLY; wm_number "$total" 1048576; sum=$REPLY
                wm_line "$pid $owner $command"; wm_line "  R $a W $b R+W $sum MiB/s"
            done
        fi
        ((${#WM_TOP_IO[@]})) || wm_line 'No readable I/O measurements.' "$DIM"
        wm_line "${WM_PROCESS_NOTE:-I/O unavailable}; CPU 100%=1 logical CPU" "$DIM"
    fi
}
wm_panel_title() {
    local text="--- $1 " width=$2
    ((${#text}>width)) && text=${text:0:width}
    wm_repeat "$H" "$((width-${#text}))"; REPLY="${text/---/$H$H$H}$REPLY"
}
wm_render_process_linear() {
    local row=$1 type=$2 pid owner amount command value
    IFS='|' read -r pid owner amount command <<< "$row"
    if [[ $type == cpu ]]; then wm_number "$amount" 10; value="$REPLY%"; else wm_number "$amount" 1024; value="$REPLY MiB"; fi
    wm_line "$pid $owner $value $command"
}
wm_render_sessions() {
    local row name tty stamp host text
    wm_section "Current sessions (${#WM_SESSION_ROWS[@]}; $WM_SESSIONS_NOTE)"
    if ((WM_WIDTH>=70)); then
        wm_line 'USER         TTY          LOGIN              SOURCE' "$DIM"
        for row in "${WM_SESSION_ROWS[@]}"; do
            IFS='|' read -r name tty stamp host <<< "$row"
            wm_fit "$name" 12; text=$REPLY; wm_fit "$tty" 12; text+=" $REPLY"; wm_fit "$stamp" 18; text+=" $REPLY"
            wm_fit "$host" "$((WM_WIDTH-45))"; text+=" $REPLY"; wm_line "$text"
        done
    else
        for row in "${WM_SESSION_ROWS[@]}"; do IFS='|' read -r name tty stamp host <<< "$row"; wm_line "$name $tty $stamp"; wm_line "  $host"; done
    fi
    ((${#WM_SESSION_ROWS[@]})) || wm_line 'No session rows reported.' "$DIM"
}
wm_render() {
    local row mount used total avail
    wm_header
    wm_kv 'Logged as' "$WM_USER@$WM_HOST"
    wm_kv System "$WM_OS | $WM_ARCH | $WM_TYPE"
    $SHOW_KERNEL && wm_kv Kernel "$WM_KERNEL"
    $SHOW_HARDWARE && wm_kv CPU "$WM_CPU_MODEL ($WM_CORES logical)"
    wm_kv Uptime "$WM_UPTIME"
    $SHOW_NETWORK && wm_kv Network "$WM_IPS"
    wm_kv Load "$WM_LOAD"
    if $SHOW_MEMORY || $SHOW_SWAP || $SHOW_STORAGE; then
        wm_section Resources
        if $SHOW_MEMORY; then
            if ((WM_MEM_AVAILABLE<0)); then wm_resource RAM -1 "$WM_MEM_TOTAL"; else wm_resource RAM "$((WM_MEM_TOTAL-WM_MEM_AVAILABLE))" "$WM_MEM_TOTAL"; fi
        fi
        if $SHOW_SWAP; then
            if ((WM_SWAP_TOTAL<0 || WM_SWAP_FREE<0)); then wm_kv Swap unavailable
            elif ((WM_SWAP_TOTAL)); then wm_resource Swap "$((WM_SWAP_TOTAL-WM_SWAP_FREE))" "$WM_SWAP_TOTAL"; else wm_kv Swap 'none configured'; fi
        fi
        if $SHOW_STORAGE; then
            for row in "${WM_DISKS[@]}"; do IFS='|' read -r mount used total avail <<< "$row"; wm_resource "Disk $mount" "$used" "$total"; done
            ((${#WM_DISKS[@]})) || wm_kv Storage 'unavailable (local mounted filesystems)'
        fi
    fi
    if $SHOW_SERVICES; then wm_render_services; elif $SHOW_UPDATES; then wm_kv Updates "$WM_UPDATES"; fi
    wm_render_processes
    $SHOW_SESSIONS && wm_render_sessions
    if $SHOW_RECENT_LOGINS; then
        wm_section "Recent logins ($WM_USER)"
        for row in "${WM_HISTORY[@]}"; do wm_line "$row" "$DIM"; done
        ((${#WM_HISTORY[@]})) || wm_line 'No readable recent history.' "$DIM"
    fi
    $WM_BUDGET_EXHAUSTED && wm_line 'Collection budget reached; unavailable/partial fields are labelled.' "$YLW"
    [[ -n $WM_FIXTURE ]] && wm_line 'SIMULATED fixture; not measurements from your machine.' "$YLW"
    [[ -n $MOTD_FOOTER ]] && { wm_clean "$MOTD_FOOTER"; wm_line "$REPLY" "$DIM"; }
    return 0
}
wm_help() {
    printf '%s\n' 'Interactive Workshop MOTD 2.0.0 (EXT-IT derivative)' \
      'sudo bash workshop-motd.sh --install      Install/migrate one runtime file' \
      'sudo bash workshop-motd.sh --uninstall    Remove only the standalone file' \
      'bash workshop-motd.sh --show             Render manually' \
      'Options: --plain --ascii --width N --details --profile --version' \
      'Development: --show --fixture DIR (data files; visibly labelled)' \
      'Automatic output: interactive Bash SSH login with a terminal, once per session.'
}
wm_main() {
    local first=${1:---show} self=${BASH_SOURCE[0]} started
    case $first in
        --install) (($#==1)) || return 2; wm_install "$self"; return $? ;;
        --uninstall) (($#==1)) || return 2; wm_uninstall; return $? ;;
        --help|-h) wm_help; return 0 ;; --version) printf '%s\n' "$WM_VERSION"; return 0 ;;
    esac
    while (($#)); do
        case $1 in
            --show) ;; --plain) COLOR=never ;; --ascii) UNICODE=never ;; --details) SHOW_SECURITY_DETAIL=true ;;
            --profile) WM_PROFILE=true ;;
            --width) shift; [[ ${1:-} =~ ^[0-9]+$ ]] && ((10#$1>=10 && 10#$1<=500)) || { printf 'Invalid width (10..500).\n' >&2; return 2; }; WM_COLUMNS=$1 ;;
            --fixture) shift; [[ -n ${1:-} && -d $1 ]] || { printf 'Fixture directory required.\n' >&2; return 2; }; WM_FIXTURE=$1 ;;
            *) printf 'Unknown option: %s\n' "$1" >&2; return 2 ;;
        esac
        shift
    done
    [[ $TOP_COUNT =~ ^([1-9]|10)$ ]] || TOP_COUNT=3
    [[ $MARGIN =~ ^[0-4]$ ]] || MARGIN=2
    [[ $MAX_WIDTH =~ ^[0-9]{2,3}$ ]] && ((10#$MAX_WIDTH>=20 && 10#$MAX_WIDTH<=500)) || MAX_WIDTH=160
    [[ $TOTAL_BUDGET_MS =~ ^[0-9]{2,4}$ ]] && ((10#$TOTAL_BUDGET_MS>=10 && 10#$TOTAL_BUDGET_MS<=5000)) || TOTAL_BUDGET_MS=400
    [[ $PROBE_TIMEOUT_MS =~ ^[0-9]{1,4}$ ]] && ((10#$PROBE_TIMEOUT_MS>=1 && 10#$PROBE_TIMEOUT_MS<=5000)) || PROBE_TIMEOUT_MS=150
    # Treat accepted leading-zero settings as decimal in later arithmetic too.
    MAX_WIDTH=$((10#$MAX_WIDTH)); TOTAL_BUDGET_MS=$((10#$TOTAL_BUDGET_MS)); PROBE_TIMEOUT_MS=$((10#$PROBE_TIMEOUT_MS))
    if [[ -n $WM_FIXTURE ]]; then WM_PROC=$WM_FIXTURE/proc; WM_PASSWD=$WM_FIXTURE/passwd; fi
    wm_now_ms; WM_DEADLINE_MS=$((WM_NOW_MS+TOTAL_BUDGET_MS)); wm_stamp; started=$WM_US
    wm_stage capabilities wm_capabilities
    wm_stage system wm_collect_system
    $SHOW_NETWORK && wm_stage network wm_collect_network
    $SHOW_STORAGE && wm_stage filesystems wm_collect_disks
    $SHOW_SESSIONS && wm_stage sessions wm_collect_sessions
    $SHOW_SERVICES && wm_stage services wm_collect_services
    wm_stage history_updates wm_collect_history_updates
    if $SHOW_TOP_CPU || $SHOW_TOP_RAM || $SHOW_TOP_IO; then
        wm_stage processes wm_collect_processes "$WM_PROC" "$WM_PASSWD" "${WM_FIXTURE:+$WM_FIXTURE/ps}" "${WM_FIXTURE:+100}"
    fi
    wm_stage render wm_render
    if $WM_PROFILE; then
        wm_stamp
        printf 'stage\tmicroseconds\n' >&2
        printf '%b\n' "${WM_PROFILES[@]}" >&2
        printf 'total\t%d\n' "$((WM_US-started))" >&2
    fi
    return 0
}

if ((BASH_VERSINFO[0]<4)); then
    printf 'Workshop MOTD requires Bash 4 or newer.\n' >&2
elif [[ ${BASH_SOURCE[0]} != "$0" ]]; then
    wm_main --show || :
else
    wm_main "$@"
fi
) || {
    # An optional greeting must never turn a sourced login profile into a failure.
    if [[ ${BASH_SOURCE[0]} == "$0" ]]; then exit 1; fi
}
#                                  Apache License
#                            Version 2.0, January 2004
#                         http://www.apache.org/licenses/
# 
#    TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION
# 
#    1. Definitions.
# 
#       "License" shall mean the terms and conditions for use, reproduction,
#       and distribution as defined by Sections 1 through 9 of this document.
# 
#       "Licensor" shall mean the copyright owner or entity authorized by
#       the copyright owner that is granting the License.
# 
#       "Legal Entity" shall mean the union of the acting entity and all
#       other entities that control, are controlled by, or are under common
#       control with that entity. For the purposes of this definition,
#       "control" means (i) the power, direct or indirect, to cause the
#       direction or management of such entity, whether by contract or
#       otherwise, or (ii) ownership of fifty percent (50%) or more of the
#       outstanding shares, or (iii) beneficial ownership of such entity.
# 
#       "You" (or "Your") shall mean an individual or Legal Entity
#       exercising permissions granted by this License.
# 
#       "Source" form shall mean the preferred form for making modifications,
#       including but not limited to software source code, documentation
#       source, and configuration files.
# 
#       "Object" form shall mean any form resulting from mechanical
#       transformation or translation of a Source form, including but
#       not limited to compiled object code, generated documentation,
#       and conversions to other media types.
# 
#       "Work" shall mean the work of authorship, whether in Source or
#       Object form, made available under the License, as indicated by a
#       copyright notice that is included in or attached to the work
#       (an example is provided in the Appendix below).
# 
#       "Derivative Works" shall mean any work, whether in Source or Object
#       form, that is based on (or derived from) the Work and for which the
#       editorial revisions, annotations, elaborations, or other modifications
#       represent, as a whole, an original work of authorship. For the purposes
#       of this License, Derivative Works shall not include works that remain
#       separable from, or merely link (or bind by name) to the interfaces of,
#       the Work and Derivative Works thereof.
# 
#       "Contribution" shall mean any work of authorship, including
#       the original version of the Work and any modifications or additions
#       to that Work or Derivative Works thereof, that is intentionally
#       submitted to Licensor for inclusion in the Work by the copyright owner
#       or by an individual or Legal Entity authorized to submit on behalf of
#       the copyright owner. For the purposes of this definition, "submitted"
#       means any form of electronic, verbal, or written communication sent
#       to the Licensor or its representatives, including but not limited to
#       communication on electronic mailing lists, source code control systems,
#       and issue tracking systems that are managed by, or on behalf of, the
#       Licensor for the purpose of discussing and improving the Work, but
#       excluding communication that is conspicuously marked or otherwise
#       designated in writing by the copyright owner as "Not a Contribution."
# 
#       "Contributor" shall mean Licensor and any individual or Legal Entity
#       on behalf of whom a Contribution has been received by Licensor and
#       subsequently incorporated within the Work.
# 
#    2. Grant of Copyright License. Subject to the terms and conditions of
#       this License, each Contributor hereby grants to You a perpetual,
#       worldwide, non-exclusive, no-charge, royalty-free, irrevocable
#       copyright license to reproduce, prepare Derivative Works of,
#       publicly display, publicly perform, sublicense, and distribute the
#       Work and such Derivative Works in Source or Object form.
# 
#    3. Grant of Patent License. Subject to the terms and conditions of
#       this License, each Contributor hereby grants to You a perpetual,
#       worldwide, non-exclusive, no-charge, royalty-free, irrevocable
#       (except as stated in this section) patent license to make, have made,
#       use, offer to sell, sell, import, and otherwise transfer the Work,
#       where such license applies only to those patent claims licensable
#       by such Contributor that are necessarily infringed by their
#       Contribution(s) alone or by combination of their Contribution(s)
#       with the Work to which such Contribution(s) was submitted. If You
#       institute patent litigation against any entity (including a
#       cross-claim or counterclaim in a lawsuit) alleging that the Work
#       or a Contribution incorporated within the Work constitutes direct
#       or contributory patent infringement, then any patent licenses
#       granted to You under this License for that Work shall terminate
#       as of the date such litigation is filed.
# 
#    4. Redistribution. You may reproduce and distribute copies of the
#       Work or Derivative Works thereof in any medium, with or without
#       modifications, and in Source or Object form, provided that You
#       meet the following conditions:
# 
#       (a) You must give any other recipients of the Work or
#           Derivative Works a copy of this License; and
# 
#       (b) You must cause any modified files to carry prominent notices
#           stating that You changed the files; and
# 
#       (c) You must retain, in the Source form of any Derivative Works
#           that You distribute, all copyright, patent, trademark, and
#           attribution notices from the Source form of the Work,
#           excluding those notices that do not pertain to any part of
#           the Derivative Works; and
# 
#       (d) If the Work includes a "NOTICE" text file as part of its
#           distribution, then any Derivative Works that You distribute must
#           include a readable copy of the attribution notices contained
#           within such NOTICE file, excluding those notices that do not
#           pertain to any part of the Derivative Works, in at least one
#           of the following places: within a NOTICE text file distributed
#           as part of the Derivative Works; within the Source form or
#           documentation, if provided along with the Derivative Works; or,
#           within a display generated by the Derivative Works, if and
#           wherever such third-party notices normally appear. The contents
#           of the NOTICE file are for informational purposes only and
#           do not modify the License. You may add Your own attribution
#           notices within Derivative Works that You distribute, alongside
#           or as an addendum to the NOTICE text from the Work, provided
#           that such additional attribution notices cannot be construed
#           as modifying the License.
# 
#       You may add Your own copyright statement to Your modifications and
#       may provide additional or different license terms and conditions
#       for use, reproduction, or distribution of Your modifications, or
#       for any such Derivative Works as a whole, provided Your use,
#       reproduction, and distribution of the Work otherwise complies with
#       the conditions stated in this License.
# 
#    5. Submission of Contributions. Unless You explicitly state otherwise,
#       any Contribution intentionally submitted for inclusion in the Work
#       by You to the Licensor shall be under the terms and conditions of
#       this License, without any additional terms or conditions.
#       Notwithstanding the above, nothing herein shall supersede or modify
#       the terms of any separate license agreement you may have executed
#       with Licensor regarding such Contributions.
# 
#    6. Trademarks. This License does not grant permission to use the trade
#       names, trademarks, service marks, or product names of the Licensor,
#       except as required for reasonable and customary use in describing the
#       origin of the Work and reproducing the content of the NOTICE file.
# 
#    7. Disclaimer of Warranty. Unless required by applicable law or
#       agreed to in writing, Licensor provides the Work (and each
#       Contributor provides its Contributions) on an "AS IS" BASIS,
#       WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or
#       implied, including, without limitation, any warranties or conditions
#       of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A
#       PARTICULAR PURPOSE. You are solely responsible for determining the
#       appropriateness of using or redistributing the Work and assume any
#       risks associated with Your exercise of permissions under this License.
# 
#    8. Limitation of Liability. In no event and under no legal theory,
#       whether in tort (including negligence), contract, or otherwise,
#       unless required by applicable law (such as deliberate and grossly
#       negligent acts) or agreed to in writing, shall any Contributor be
#       liable to You for damages, including any direct, indirect, special,
#       incidental, or consequential damages of any character arising as a
#       result of this License or out of the use or inability to use the
#       Work (including but not limited to damages for loss of goodwill,
#       work stoppage, computer failure or malfunction, or any and all
#       other commercial damages or losses), even if such Contributor
#       has been advised of the possibility of such damages.
# 
#    9. Accepting Warranty or Additional Liability. While redistributing
#       the Work or Derivative Works thereof, You may choose to offer,
#       and charge a fee for, acceptance of support, warranty, indemnity,
#       or other liability obligations and/or rights consistent with this
#       License. However, in accepting such obligations, You may act only
#       on Your own behalf and on Your sole responsibility, not on behalf
#       of any other Contributor, and only if You agree to indemnify,
#       defend, and hold each Contributor harmless for any liability
#       incurred by, or claims asserted against, such Contributor by reason
#       of your accepting any such warranty or additional liability.
# 
#    END OF TERMS AND CONDITIONS
# 
#    APPENDIX: How to apply the Apache License to your work.
# 
#       To apply the Apache License to your work, attach the following
#       boilerplate notice, with the fields enclosed by brackets "[]"
#       replaced with your own identifying information. (Don't include
#       the brackets!)  The text should be enclosed in the appropriate
#       comment syntax for the file format. We also recommend that a
#       file or class name and description of purpose be included on the
#       same "printed page" as the copyright notice for easier
#       identification within third-party archives.
# 
#    Copyright 2026 EXT IT GmbH
# 
#    Licensed under the Apache License, Version 2.0 (the "License");
#    you may not use this file except in compliance with the License.
#    You may obtain a copy of the License at
# 
#        http://www.apache.org/licenses/LICENSE-2.0
# 
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS,
#    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#    See the License for the specific language governing permissions and
#    limitations under the License.
