# Sourced by deploy.sh after resolving the Compose configuration.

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
