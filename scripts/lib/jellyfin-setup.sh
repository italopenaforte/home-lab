# Sourced by deploy.sh after resolving the Compose configuration.

# An .env written for the Emby-only stack may still say EMBY_PORT=8096, which is
# now Jellyfin's default; Docker would fail later with a less obvious message.
check_media_ports() {
  [[ "$JELLYFIN_PORT" != "$EMBY_PORT" ]] && return 0
  echo "Erro: JELLYFIN_PORT e EMBY_PORT usam a mesma porta ($JELLYFIN_PORT). Defina EMBY_PORT=8097 no .env." >&2
  return 1
}

# Jellyfin fills every element missing from this file with its own default, so
# only the hardware-acceleration choices are written here.
seed_jellyfin_encoding() {
  local target="$CONFIG_ROOT/jellyfin/config/encoding.xml"
  # An existing file is the operator's (or Jellyfin's) and is never rewritten.
  [[ ! -e "$target" ]] || return 0

  mkdir -p "$(dirname "$target")"
  cat > "$target" <<'XML'
<?xml version="1.0" encoding="utf-8"?>
<EncodingOptions xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema">
  <HardwareAccelerationType>qsv</HardwareAccelerationType>
  <EnableTonemapping>true</EnableTonemapping>
  <EnableVppTonemapping>true</EnableVppTonemapping>
  <HardwareDecodingCodecs>
    <string>h264</string>
    <string>hevc</string>
    <string>mpeg2video</string>
    <string>vc1</string>
    <string>vp8</string>
    <string>vp9</string>
    <string>av1</string>
  </HardwareDecodingCodecs>
</EncodingOptions>
XML
  echo "Aceleração por GPU (Intel Quick Sync) configurada para o Jellyfin."
}

start_media_stack() {
  # A container from before this change may still hold the Jellyfin ports
  # (8096/tcp, 7359/udp). Recreate it on its new port first, or Docker refuses
  # to start Jellyfin.
  docker compose up -d emby
  docker compose up -d
}

wait_for_jellyfin() {
  local attempt
  echo "Aguardando o Jellyfin responder (até aproximadamente 3 minutos)..."
  for (( attempt=0; attempt<36; attempt++ )); do
    if curl --noproxy '*' -fsS --max-time 3 "http://127.0.0.1:$JELLYFIN_PORT/health" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  docker compose logs --tail=50 jellyfin >&2 || true
  echo "Erro: Jellyfin não respondeu. Confira os logs acima e execute o deploy novamente após corrigir a causa." >&2
  return 1
}
