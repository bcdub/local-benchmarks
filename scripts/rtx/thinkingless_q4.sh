#!/usr/bin/env bash
# Run a pinned text-only compatibility and quality pass after the existing GPU campaigns.
set -euo pipefail
cd "$HOME/glimmer-tests"
host=$(hostname -s)
case $host in
 rtx5090) blockers=(part13-native-fallback part13-glimmer-cap-retry);;
 rtx5000) blockers=(part13-native-priority part13-glimmer-basalt);;
 *) exit 2;;
esac
for unit in "${blockers[@]}"; do
 while systemctl is-active --quiet "$unit"; do sleep 30; done
done
exec 9>campaign.lock
flock -w 14400 9
base=$PWD/part13/thinkingless-q4
out=$PWD/part13-results/part13-thinkingless-q4/glimmer-llamacpp-8192
mkdir -p "$base/engine" "$out/localsuite"
rev=93d5594a93cd716aa70d5c0f8b9ae901c3b9fb3c
repo=Ash-Eriga/Muse-Glimmer-1.5-30B-Thinkingless-GGUF
weights=Muse-Glimmer-1.5-30B-Thinkingless-Q4_K_M.gguf
model_sha=0acd1cb62b6f9cbfd421e7ddaf9306a12818931addf1278238d7401f69dae5c2
tag=b13810
artifact=llama-b13810-bin-ubuntu-cuda-12.8-x64.tar.gz
runtime=cudart-llama-b13810-bin-ubuntu-cuda-12.8-x64.tar.gz
rel=https://github.com/ggml-org/llama.cpp/releases/download/$tag
port=8019
url=http://127.0.0.1:$port
pid= restore=0 stage=download
export rev repo weights model_sha tag port
python3 -c 'import json,os; e=os.environ; print(json.dumps(dict(model=e["repo"],revision=e["rev"],file=e["weights"],sha256=e["model_sha"],engine="llama.cpp "+e["tag"]+" CUDA 12.8",host="127.0.0.1",port=int(e["port"]),context=8192,slots=1,gpu_layers=999,vision=False)))' > "$out/launch.json"
finish(){
 local rc=$?
 if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || :; wait "$pid" 2>/dev/null || :; fi
 if ((restore)); then
  if sudo -kn docker start glimmer-throughput >/dev/null; then
   for ((i=0;i<90;i++)); do
    if curl -fsS --max-time 3 http://127.0.0.1:8015/v1/models >/dev/null; then echo ORIGINAL_RESTORED; break; fi
    sleep 3
   done
  fi
 fi
 printf '{"phase":"%s","exit":%s}\n' "$stage" "$rc" > "$out/status.json"
}
trap finish EXIT
printf '{"phase":"starting","exit":null}\n' > "$out/status.json"
fetch(){
 local dest=$1 hash=$2 remote=$3
 if [[ ! -s $dest ]]; then
  curl -fL --retry 3 --connect-timeout 12 --max-time 7200 -C - -o "$dest.part" "$remote"
  printf '%s  %s\n' "$hash" "$dest.part" | sha256sum --check
  mv "$dest.part" "$dest"
 else
  printf '%s  %s\n' "$hash" "$dest" | sha256sum --check
 fi
}
fetch "$base/$artifact" bfe0430544ec18e4cf14808b395f1ab0a96520976c927aa2cdc8050dad319a3e "$rel/$artifact"
fetch "$base/$runtime" a0c341c72365ae22b2088f9824aaab801e3099fbfafc2270eca9b05cf7d748ad "$rel/$runtime"
for v in "$artifact" "$runtime"; do tar -xzf "$base/$v" -C "$base/engine"; done
stage=launch
bin=$(find "$base/engine" -type f -name llama-server -print -quit)
[[ -n $bin ]] && [[ -x $bin ]]
export LD_LIBRARY_PATH="$(dirname "$bin"):$(find "$base/engine" -type f -name 'libcudart.so*' -printf '%h\n' | sort -u | paste -sd:):${LD_LIBRARY_PATH:-}"
if ldd "$bin" | grep -F 'libgomp.so.1 => not found'; then
 stage=runtime
 mkdir -p "$base/ubuntu-runtime"
 (cd "$base/ubuntu-runtime"; apt-get -o Acquire::Retries=3 download libgomp1; for pkg in ./libgomp1_*.deb; do dpkg-deb -x "$pkg" .; done)
 export LD_LIBRARY_PATH="$base/ubuntu-runtime/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH"
fi
"$bin" --version
stage=weights
fetch "$base/$weights" "$model_sha" "https://huggingface.co/$repo/resolve/$rev/$weights"
stage=launch
[[ -z $(ss -H -ltn "sport = :$port") ]]
if [[ $host == rtx5090 ]] && [[ $(sudo -kn docker inspect -f '{{.State.Running}}' glimmer-throughput) == true ]]; then
 restore=1
 sudo -kn docker stop -t 30 glimmer-throughput
fi
"$bin" --model "$base/$weights" --alias thinkingless-q4-k-m --host 127.0.0.1 --port "$port" --ctx-size 8192 --parallel 1 --n-gpu-layers 999 --jinja > "$out/server.log" 2>&1 &
pid=$!
ready=0
for ((i=0;i<120;i++)); do
 kill -0 "$pid" 2>/dev/null || { tail -20 "$out/server.log"; exit 3; }
 if curl -fsS --max-time 3 "$url/v1/models" > "$out/models.tmp" && grep -q thinkingless-q4-k-m "$out/models.tmp"; then mv "$out/models.tmp" "$out/models.json"; ready=1; break; fi
 sleep 5
done
[[ $ready == 1 ]]
gpu_mib=$(nvidia-smi --query-compute-apps=pid,used_gpu_memory --format=csv,noheader,nounits | awk -F, -v p="$pid" '$1+0==p {total+=$2; seen=1} END{if(seen) print total}')
[[ $gpu_mib =~ ^[0-9]+$ ]] && ((gpu_mib >= 15000))
printf '{"gpu_process_memory_mib":%s,"minimum_mib":15000,"model_endpoint_ready":true}\n' "$gpu_mib" > "$out/runtime.json"
stage=smoke
timeout 180 python3 -u ./part13-probe.py "$url" "$out" 8192 --smoke
stage=short
timeout 1800 python3 -u ./part13-probe.py "$url" "$out" 8192 --ab
stage=quality
(cd suite; timeout 9000 python3 -u glimmer_suite.py --base "$url" --out "$out/localsuite" --max-context 8192 --skip-prefill --skip-concurrency)
stage=complete
