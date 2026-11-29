# Configuração da stack de mídia

Substitua `IP_DO_SERVIDOR` pelo endereço reservado no roteador.

## 1. qBittorrent

Acesse `http://IP_DO_SERVIDOR:8080`, consulte a senha temporária nos logs e
troque-a imediatamente:

```bash
docker compose logs qbittorrent
```

Configure:

- pasta padrão: `/data/torrents`;
- pasta para downloads incompletos: `/data/torrents/incomplete`;
- categoria `movies`: `/data/torrents/movies`;
- categoria `tv`: `/data/torrents/tv`;
- uma meta de ratio ou tempo de seed compatível com o espaço disponível;
- pausa dos downloads quando restarem aproximadamente 50 GB no disco.

Não use `/downloads`: todos os serviços precisam enxergar os mesmos caminhos
dentro dos containers para que os hardlinks funcionem.

## 2. Radarr e Sonarr

Acesse Radarr em `http://IP_DO_SERVIDOR:7878` e Sonarr em
`http://IP_DO_SERVIDOR:8989`.

Crie estas bibliotecas:

- Radarr: `/data/library/movies`;
- Sonarr: `/data/library/tv`.

Nos dois serviços, adicione o cliente de download qBittorrent com hostname
`qbittorrent`, porta `8080` e as credenciais definidas anteriormente. Use a
categoria `movies` no Radarr e `tv` no Sonarr. Mantenha a opção de hardlinks
habilitada.

Para preservar espaço, comece com perfis 1080p e limites moderados de tamanho.

## 3. Prowlarr

Acesse `http://IP_DO_SERVIDOR:9696`, configure somente os indexadores necessários
e adicione as aplicações:

- Radarr: `http://radarr:7878`;
- Sonarr: `http://sonarr:8989`.

Use as API keys exibidas nas configurações de cada aplicação.

### FlareSolverr

Para um indexador que informe bloqueio por proteção anti-bot, abra
`Settings → Indexers → Indexer Proxies`, adicione `FlareSolverr` e configure:

```text
Name: FlareSolverr
Host: http://flaresolverr:8191
Request Max Timeout: 60
Tags: flaresolverr
```

Teste e salve. Depois edite apenas os indexadores que precisam do proxy e
adicione a mesma tag `flaresolverr`. Não deixe o campo de tags vazio, pois isso
aplicaria o proxy a todos os indexadores.

## 4. Jellyfin

Acesse `http://IP_DO_SERVIDOR:8096`, crie o usuário administrador e adicione:

- `Filmes`, do tipo filmes: `/media/movies`;
- `Séries`, do tipo séries: `/media/tv`.

O container usa a [imagem oficial](https://jellyfin.org/docs/general/installation/container),
com configuração persistente em `CONFIG_ROOT/jellyfin`, cache e arquivos
temporários de transcodificação em `CONFIG_ROOT/jellyfin-cache` e biblioteca
somente leitura.

A transcodificação por GPU não exige licença. Na primeira instalação, o
`./scripts/deploy.sh` grava `CONFIG_ROOT/jellyfin/config/encoding.xml` com
Intel Quick Sync (QSV), decodificação de H.264, HEVC, MPEG-2, VC-1, VP8, VP9 e
AV1 e tone mapping de HDR. Um arquivo que já exista nunca é sobrescrito, então
ajustes feitos em **Painel > Reprodução > Transcodificação** são preservados.

Para conferir, reproduza um arquivo com a qualidade reduzida no player (por
exemplo `720p - 4 Mbps`) e veja o comando usado:

```bash
grep -oE -- "-hwaccel [a-z]+|-codec:v:0 [a-z0-9_]+" \
  "$(ls -t /srv/media/config/jellyfin/log/FFmpeg.Transcode-*.log | head -1)"
```

A saída deve conter `-hwaccel vaapi` e `-codec:v:0 h264_qsv`. `libx264` indica
conversão por CPU: confira `/dev/dri` e os valores de `RENDER_GID` e
`VIDEO_GID` no `.env`.

Sempre prefira clientes e formatos capazes de direct play. Isso reduz consumo,
calor e uso do SSD.

Se o Jellyfin substituiu outro servidor ou foi reinstalado, o Seerr e o Bazarr
precisam ser religados: veja [return-to-jellyfin.md](return-to-jellyfin.md).

## 5. Verificação dos hardlinks

Após uma importação, compare o inode do arquivo baixado com o da biblioteca:

```bash
ls -li /srv/media/data/torrents/movies/ARQUIVO
ls -li /srv/media/data/library/movies/PASTA/ARQUIVO
```

Os números na primeira coluna devem ser iguais. Se forem diferentes, revise os
caminhos antes de continuar baixando conteúdo.

## 6. Seerr

Acesse `http://IP_DO_SERVIDOR:5055` e conclua o assistente inicial. Conecte o
Jellyfin informando o host `jellyfin`, a porta `8096` e o usuário
administrador, e adicione Radarr em `http://radarr:7878`
e Sonarr em `http://sonarr:8989`, com as respectivas API keys. Selecione as
bibliotecas e os perfis configurados anteriormente. Os pedidos feitos no Seerr
serão enviados ao Radarr ou Sonarr.

## 7. Bazarr

Acesse `http://IP_DO_SERVIDOR:6767`. Em **Settings > Sonarr** e
**Settings > Radarr**, habilite as integrações e use os hosts `sonarr` e
`radarr`, portas `8989` e `7878`, e as respectivas API keys.

Em **Settings > Languages**, crie um perfil com português brasileiro (`pt-BR`)
e associe-o a filmes e séries. Em **Settings > Providers**, configure ao menos
um provedor de legendas disponível para sua região. Salve e teste as conexões.

O Bazarr enxerga os arquivos pelos mesmos caminhos `/data/library/movies` e
`/data/library/tv` usados pelo Radarr e Sonarr. Não crie *path mappings* nesse
caso. Configure as legendas externas para ficar ao lado do vídeo, onde o
Jellyfin poderá encontrá-las.

Para que o Jellyfin atualize o item assim que a legenda chegar, habilite a
integração em **Settings > Jellyfin** com o endereço `http://jellyfin:8096` e
uma chave criada em **Painel > Chaves de API** do Jellyfin.
