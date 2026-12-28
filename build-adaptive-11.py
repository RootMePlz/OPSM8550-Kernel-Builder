"""Run python3 build-op12r-profiles.py to create the FinaSU companion ZIP."""
from zipfile import ZipFile, ZipInfo

files = {
    "README.txt": r"""OnePlus 12R Adaptive for crDroid Android 17

Keep a recoverable backup of your working boot image. Test the kernel alone first.
Disable other tuning modules and scripts, including OnePlus 12R Performance,
and reboot. Install OnePlus12R-Adaptive-v1.1.zip in FinaSU Modules and reboot.

Performance is the initial mode. Each tap on Action changes and saves the mode.
Performance -> Sustained -> Stock -> Performance
Action also displays a snapshot of the selected controls when available.
Performance uses short bursts and scheduler hints. Sustained reduces boosting.
At 38 C battery temperature both use the lighter policy. At 41 C or missing
temperature the service withdraws its CPU boost. Vendor thermal limits stay active.
Both active modes request bbr3 for new TCP connections, mq-deadline on supported
userdata storage and LZ4 before swap initialization. The ROM may override them.
The selected ZRAM algorithm appears in brackets. Active swap is never reset.

Stock restores unchanged runtime controls previously set by this module.
Reboot in Stock or disable and reboot to skip early ZRAM selection.
Kernel changes remain until you restore the previous boot image.

1.1 preserves the selected mode on updates. Both active profiles request TEO
only from menu, a 250 ms maximum read expiry on mq-deadline and a 0.5 ms
maximum SACK compression delay. Supported CPU thermal zones reduce boost at
75 C and withdraw it at 82 C. High memory PSI with active zram0 adjusts
swappiness from 80 to 100 with space, or 60 near capacity. Performance can
raise the GPU minimum one step for a single sample under heavy load when cool.
Controls without suitable readouts or write access are skipped. No overclock.
Action displays a snapshot at the last CPU phase transition.
""",
    "action.sh": r"""#!/system/bin/sh
case "$0" in */*) cd "${0%/*}" || exit 1;; esac
read -r mode < profile
case "$mode" in
 Performance) next=Sustained;;
 Sustained) next=Stock;;
 *) next=Performance;;
esac
echo "$next" > profile.new && mv profile.new profile || exit 1
echo "Selected $next. Reboot to refresh ZRAM."
sleep 5
if [ -r /dev/op12r_adaptive/status ];then cat /dev/op12r_adaptive/status
else echo "Service status unavailable. Check after reboot.";fi
""",
    "customize.sh": r"""#!/system/bin/sh
case "$(getprop ro.product.device)" in
 aston|astonc|OP5D35L1|OP5CF9L1) ;;
 *) abort "Expected OnePlus 12R or Ace 3." ;;
esac
[ "$(getprop ro.build.version.sdk)" = 37 ] || abort "Requires Android 17."
for old in /data/adb/modules/op12r_performance /data/adb/modules_update/op12r_performance; do
 if [ -d "$old" ] && [ ! -f "$old/disable" ] && [ ! -f "$old/remove" ]; then
  abort "Disable OnePlus 12R Performance and reboot first."
 fi
done
set_perm_recursive "$MODPATH" 0 0 0755 0644
for f in "$MODPATH"/*.sh;do set_perm "$f" 0 0 0755;done
saved=/data/adb/modules/op12r_adaptive/profile
if [ -r "$saved" ];then
 read -r previous < "$saved"
 case "$previous" in Stock|Sustained|Performance) echo "$previous" > "$MODPATH/profile";; esac
fi
ui_print "Reboot to activate. Action switches modes."
""",
    "module.prop": r"""id=op12r_adaptive
name=OnePlus 12R Adaptive
version=1.1
versionCode=2
author=Codex
description=Action cycles Performance, Sustained and Stock. The selected mode persists across reboots.
""",
    "post-fs-data.sh": r"""#!/system/bin/sh
case "$0" in */*) cd "${0%/*}" || exit 1;; esac
read -r mode < profile
case "$mode" in Performance|Sustained) ;; *) exit 0;; esac
z=/sys/block/zram0
[ -r "$z/disksize" ] && [ -w "$z/comp_algorithm" ] || exit 0
read -r size < "$z/disksize"
[ "$size" = 0 ] || exit 0
read -r algs < "$z/comp_algorithm"
case " $algs " in *" lz4 "*) echo lz4 > "$z/comp_algorithm" || :;; esac
""",
    "profile": r"""Performance
""",
    "service.sh": r"""#!/system/bin/sh
case "$0" in */*) cd "${0%/*}" || exit 1;; esac
umask 077
while [ "$(getprop sys.boot_completed)" != 1 ];do sleep 3;done
sleep 4
state=/dev/op12r_adaptive
mkdir "$state" || exit 1
: > "$state/changes"
value() {
 if [ "${1##*/}" = scheduler ];then
  sed -n 's/.*\[\([^]]*\)\].*/\1/p' "$1"
 else head -n 1 "$1" 2>/dev/null;fi
}
put() {
 local path="$1" want="$2" group="$3" before after
 [ -w "$path" ] && [ -r "$path" ] || return 0
 before=$(value "$path")
 [ -n "$before" ] && [ "$before" != "$want" ] || return 0
 if echo "$want" > "$path" 2>/dev/null;then
  after=$(value "$path")
  [ "$after" = "$before" ] || printf '%s|%s|%s|%s\n' "$group" "$path" "$before" "$after" >> "$state/changes"
 fi
}
restore() {
 local group path before after
 : > "$state/keep"
 while IFS='|' read -r group path before after;do
  if [ "$group" != "$1" ];then
   printf '%s|%s|%s|%s\n' "$group" "$path" "$before" "$after" >> "$state/keep"
  elif [ -w "$path" ] && [ "$(value "$path")" = "$after" ];then
   echo "$before" > "$path" || :
  fi
 done < "$state/changes"
 mv "$state/keep" "$state/changes"
}
cleanup() { restore gpu; restore memory; restore storage; restore cpu; restore base; pressure=0;lift=0;gpuwait=0; }
trap 'exit 0' INT TERM
trap 'cleanup; rm -f "$state/status" "$state/changes"; rmdir "$state"' EXIT
uint() { case "$1" in ''|*[!0-9]*) return 1;; esac; }
tcp=/proc/sys/net/ipv4
top=/dev/cpuctl/top-app
freq=/sys/devices/system/cpu/cpufreq
disk=$(awk '$5=="/data"{print $3;exit}' /proc/self/mountinfo)
disk=$(readlink -f "/sys/dev/block/$disk")
for depth in 1 2 3 4 5;do
 [ -n "$disk" ] || break
 if [ -f "$disk/partition" ];then disk=${disk%/*};fi
 set -- "$disk"/slaves/*
 [ -e "$1" ] || break
 if [ "$#" != 1 ];then disk=;break;fi
 disk=$(readlink -f "$1")
done
case "${disk##*/}" in sd[a-z]|nvme[0-9]n[0-9]) queue="$disk/queue";; *) queue=;; esac
base() {
 grep -qw bbr3 "$tcp/tcp_available_congestion_control" && put "$tcp/tcp_congestion_control" bbr3 base
 if [ -n "$queue" ] && grep -qw mq-deadline "$queue/scheduler";then
  put "$queue/scheduler" mq-deadline base
  n=$(value "$queue/read_ahead_kb")
  if uint "$n" && [ "$n" -gt 128 ];then put "$queue/read_ahead_kb" 128 base;fi
 fi
 grep -q zram /proc/swaps && put /proc/sys/vm/swappiness 80 base
}
little=1024
for capfile in /sys/devices/system/cpu/cpu[0-9]*/cpu_capacity;do
 [ -r "$capfile" ] || continue
 read -r cap < "$capfile"
 if uint "$cap" && [ "$cap" -gt 0 ] && [ "$cap" -lt "$little" ];then little=$cap;fi
done
burst=$((little * 100 / 1024 + 2))
[ "$burst" -le 48 ] || burst=48
[ "$burst" -ge 25 ] || burst=25
boost() {
 local target="$1" rate="$2" path old
 old=$(value "$top/cpu.uclamp.min")
 if uint "${old%%.*}" && [ "${old%%.*}" -lt "$target" ];then put "$top/cpu.uclamp.min" "$target" cpu;fi
 put "$top/cpu.uclamp.latency_sensitive" 1 cpu
 for path in "$freq"/policy*/walt/up_rate_limit_us "$freq"/walt/up_rate_limit_us "$freq"/policy*/schedutil/up_rate_limit_us "$freq"/schedutil/up_rate_limit_us "$freq"/policy*/schedutil/rate_limit_us "$freq"/schedutil/rate_limit_us;do
  [ -r "$path" ] || continue
  read -r old < "$path"
  if uint "$old" && [ "$old" -gt "$rate" ];then put "$path" "$rate" cpu;fi
 done
}
backlight=
for path in /sys/class/backlight/*/brightness;do
 if [ -r "$path" ];then backlight=$path;break;fi
done
load_sample() {
 local name u n s i w h q st rest busy total last diff pct prev
 peak=0
 while read -r name u n s i w h q st rest;do
  case "$name" in cpu) continue;; cpu[0-9]*) ;; *) break;; esac
  uint "${name#cpu}" || continue
  busy=$((u+n+s+h+q+st))
  total=$((busy+i+w))
  eval "last=\${t$name:-0}; prev=\${b$name:-0}"
  diff=$((total-last))
  if [ "$last" -gt 0 ] && [ "$diff" -gt 0 ];then
   pct=$(( (busy-prev)*100/diff ))
   if [ "$pct" -gt "$peak" ];then peak=$pct;fi
  fi
  eval "t$name=$total; b$name=$busy"
 done < /proc/stat
}
# No changes to the Qualcomm low-power governor or individual idle states.
idle=/sys/devices/system/cpu/cpuidle
gpu=/sys/class/kgsl/kgsl-3d0
gdev=$gpu/devfreq
tune_base() {
 local n
 n=$(value "$tcp/tcp_comp_sack_delay_ns")
 if uint "$n" && [ "$n" -gt 500000 ];then put "$tcp/tcp_comp_sack_delay_ns" 500000 base;fi
 if [ "$(value "$idle/current_governor")" = menu ] && grep -qw teo "$idle/available_governors" 2>/dev/null;then
  put "$idle/current_governor" teo base
 fi
 if [ -n "$queue" ] && [ "$(value "$queue/scheduler")" = mq-deadline ];then
  n=$(value "$queue/iosched/read_expire")
  if uint "$n" && [ "$n" -gt 250 ];then put "$queue/iosched/read_expire" 250 storage;fi
 fi
}
# Use the next supported GPU floor for one busy sample only. Never raise a ceiling.
gpu_sample() {
 local busy rest floor ceiling f pick
 if [ "$lift" = 1 ];then restore gpu;lift=0;gpuwait=3;return;fi
 if [ "$gpuwait" -gt 0 ];then gpuwait=$((gpuwait-1));return;fi
 case "$want" in Interactive|Burst) ;; *) return;; esac
 [ -r "$gpu/gpu_busy_percentage" ] && [ -r "$gdev/available_frequencies" ] || return
 read -r busy rest < "$gpu/gpu_busy_percentage"
 busy=${busy%%%}
 uint "$busy" && [ "$busy" -ge 80 ] && [ "$busy" -le 100 ] || return
 read -r floor < "$gdev/min_freq" && read -r ceiling < "$gdev/max_freq" || return
 uint "$floor" && uint "$ceiling" && [ "$floor" -gt 0 ] || return
 read -r rates < "$gdev/available_frequencies"
 pick=$ceiling
 for f in $rates;do
  if uint "$f" && [ "$f" -gt "$floor" ] && [ "$f" -lt "$pick" ];then pick=$f;fi
 done
 if [ "$pick" -le $((ceiling / 2)) ];then put "$gdev/min_freq" "$pick" gpu;lift=1;fi
}
memory_sample() {
 local kind avg rest used total dev type pr target
 target=0
 if [ -r /proc/pressure/memory ] && [ -r /proc/swaps ];then
  read -r kind avg rest < /proc/pressure/memory
  avg=${avg#avg10=};avg=${avg%%.*}
  if [ "$kind" = some ] && uint "$avg";then
   while read -r dev type total used pr;do
    case "$dev" in */zram0) ;; *) continue;; esac
    uint "$total" && uint "$used" && [ "$total" -gt 0 ] || break
    if [ "$avg" -ge 8 ] || { [ "$pressure" != 0 ] && [ "$avg" -gt 3 ]; };then
     if [ $((used*100/total)) -ge 85 ];then target=60
     elif [ "$warm" = 0 ] && [ "$hot" = 0 ];then target=100;fi
    fi
    break
   done < /proc/swaps
  fi
 fi
 if [ "$target" != "$pressure" ];then
  restore memory
  if [ "$target" != 0 ] && [ "$(value /proc/sys/vm/swappiness)" = 80 ];then put /proc/sys/vm/swappiness "$target" memory;fi
  pressure=$target
 fi
}
# Use CPU package sensors when exported in millidegrees, plus the battery guard.
sensors=
for zone in /sys/class/thermal/thermal_zone*;do
 [ -r "$zone/type" ] || continue
 read -r kind < "$zone/type"
 case "$kind" in cpu[0-9]*-thermal|cpu-thermal|cpu[0-9]*-usr|cpu[0-9]*-0|soc-thermal) sensors="$sensors $zone/temp";; esac
done
thermal_sample() {
 local sensor c max=0
 for sensor in $sensors;do
  [ -r "$sensor" ] && read -r c < "$sensor" || continue
  if uint "$c" && [ "$c" -ge 10000 ] && [ "$c" -gt "$max" ];then max=$c;fi
 done
 if [ "$max" -ge 82000 ];then package=2
 elif [ "$max" -ge 75000 ];then package=1
 elif [ "$max" -lt 70000 ];then package=0;fi
}
pressure=0;lift=0;gpuwait=0;package=0
mode=;phase=;hot=0;warm=0;lastpid=;cooldown=0
while [ ! -f disable ] && [ ! -f remove ];do
 read -r next < profile || next=Stock
 case "$next" in Performance|Sustained) ;; *) next=Stock;; esac
 if [ "$mode" != "$next" ];then
  cleanup
  mode=$next;phase=;lastpid=;cooldown=0
  if [ "$mode" != Stock ];then base;tune_base;fi
 fi
 want=Idle;temp=;light=;pid=;delay=4
 if [ "$mode" != Stock ];then
  [ -r /sys/class/power_supply/battery/temp ] && read -r temp < /sys/class/power_supply/battery/temp
  [ -n "$backlight" ] && read -r light < "$backlight"
  [ -r "$top/cgroup.procs" ] && read -r pid < "$top/cgroup.procs"
  if ! uint "$temp" || [ "$temp" -lt 50 ] || [ "$temp" -ge 410 ];then hot=1
  elif [ "$temp" -le 385 ];then hot=0;fi
  if uint "$temp" && [ "$temp" -ge 380 ];then warm=1
  elif uint "$temp" && [ "$temp" -le 365 ];then warm=0;fi
  thermal_sample
  if [ "$hot" = 1 ] || [ "$package" = 2 ];then want=ThermalBackoff
  elif uint "$light" && [ "$light" -gt 0 ] && uint "$pid";then
   load_sample
   delay=2;want=Interactive
   if [ "$package" = 1 ] || [ "$warm" = 1 ] || [ "$mode" = Sustained ];then want=Sustained
   elif [ "$cooldown" -gt 0 ];then cooldown=$((cooldown-1))
   elif [ "$peak" -ge 75 ] || [ "$pid" != "$lastpid" ];then want=Burst;cooldown=3;fi
   lastpid=$pid
  else lastpid=;fi
  gpu_sample
  memory_sample
 fi
 if [ "$phase" != "$want" ];then
  restore cpu
  case "$want" in
   Burst) boost "$burst" 500;;
   Interactive) boost 15 1000;;
   Sustained) boost 7 1500;;
  esac
  phase=$want
  {
   echo "$mode / $phase"
   echo "Idle governor $(value "$idle/current_governor")"
   echo "Swappiness $(value /proc/sys/vm/swappiness)"
   echo "GPU floor $(value "$gdev/min_freq")"
   echo "TCP $(value "$tcp/tcp_congestion_control")"
   echo "ZRAM $(value /sys/block/zram0/comp_algorithm)"
   echo "Top-app minimum $(value "$top/cpu.uclamp.min")"
   if [ -n "$queue" ];then echo "I/O $(value "$queue/scheduler")";fi
  } > "$state/status.new"
  mv "$state/status.new" "$state/status"
 fi
 sleep "$delay"
done
""",
}

if __name__ == "__main__":
    with ZipFile("OnePlus12R-Adaptive-v1.1.zip", "w") as archive:
        for name, contents in files.items():
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(entry, contents)
