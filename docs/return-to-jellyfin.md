# Voltar para o Jellyfin

O Jellyfin sobe ao lado do Emby. A biblioteca é a mesma (`DATA_ROOT/library`,
montada em `/media` somente para leitura nos dois) e nada do Emby é apagado.
`./scripts/deploy.sh` nunca para nem remove o container de nenhum dos dois.

| Servidor | Endereço | Configuração |
| --- | --- | --- |
| Jellyfin | `http://IP_DO_SERVIDOR:8096` | `CONFIG_ROOT/jellyfin` |
| Emby | `http://IP_DO_SERVIDOR:8097` | `CONFIG_ROOT/emby` |

O `.env` pode trocar essas portas com `JELLYFIN_PORT` e `EMBY_PORT`. A
descoberta automática na rede (`7359/udp`) fica com o Jellyfin; clientes do Emby
precisam do endereço digitado enquanto ele existir.

No servidor, atualize o repositório e execute:

```bash
./scripts/deploy.sh
```

O deploy recria o Emby na porta nova, sobe o Jellyfin e espera
`http://127.0.0.1:8096/health` responder antes de informar sucesso.

## 1. Assistente inicial

Abra `http://IP_DO_SERVIDOR:8096`, crie o administrador e adicione as
bibliotecas com estes nomes, que o Seerr e o Bazarr já conhecem:

- `Filmes`, do tipo filmes: `/media/movies`;
- `Séries`, do tipo séries: `/media/tv`.

Aguarde a varredura terminar antes de seguir.

## 2. Conferir a GPU

A aceleração por Intel Quick Sync já vem configurada pelo deploy. Faça o teste
descrito na seção Jellyfin de [media-setup.md](media-setup.md): o comando do
ffmpeg deve conter `-codec:v:0 h264_qsv`.

## 3. Religar o Seerr

O Seerr guarda o administrador pelo identificador que o Jellyfin antigo deu ao
usuário, mais uma chave de API daquele servidor. Um Jellyfin recém-instalado
gera identificadores novos, então entrar direto criaria um segundo usuário sem
os pedidos. O caminho abaixo faz o Seerr mostrar a tela de conexão de novo e
reaproveitar o usuário existente, com todos os pedidos.

```bash
mkdir -p backups
tar -czf "backups/seerr-$(date +%Y%m%d-%H%M%S).tar.gz" -C /srv/media/config seerr
docker compose stop seerr
python3 - <<'PY'
import json
path = "/srv/media/config/seerr/settings.json"
settings = json.load(open(path))
settings["main"]["mediaServerType"] = 4  # servidor de mídia não configurado
settings["public"]["initialized"] = False  # reabre o assistente do Seerr
json.dump(settings, open(path, "w"), indent=1, ensure_ascii=False)
PY
docker compose start seerr
```

Ajuste `/srv/media/config` se o `CONFIG_ROOT` for outro. Depois abra
`http://IP_DO_SERVIDOR:5055`: o Seerr mostra o assistente de configuração.
Escolha Jellyfin e informe o host `jellyfin`, a porta `8096` e o administrador
criado no passo 1. No passo seguinte, sincronize e habilite `Filmes` e
`Séries`. Radarr e Sonarr já aparecem configurados; conclua o assistente.

Confira que nada se perdeu:

```bash
python3 - <<'PY'
import glob, json, sqlite3
settings = json.load(open("/srv/media/config/seerr/settings.json"))
print("tipo de servidor:", settings["main"]["mediaServerType"], "(2 = Jellyfin)")
print("assistente concluído:", settings["public"]["initialized"])
db = sqlite3.connect(glob.glob("/srv/media/config/seerr/db/*.sqlite3")[0])
print("usuários:", db.execute("select count(*) from user").fetchone()[0])
print("pedidos:", db.execute("select count(*) from media_request").fetchone()[0])
PY
```

Se o login falhar ou os números mudarem, pare o Seerr, restaure o backup sobre
`CONFIG_ROOT/seerr` e inicie de novo: o estado volta ao de antes.

## 4. Chave do Bazarr

No Jellyfin, crie uma chave em **Painel > Chaves de API**. No Bazarr, em
**Settings > Jellyfin**, mantenha o endereço `http://jellyfin:8096`, cole a
chave, teste a conexão e selecione de novo as bibliotecas `Filmes` e `Séries`.

## 5. Importar o que já foi assistido no Emby

O script copia do Emby para o Jellyfin os filmes e episódios vistos e a posição
dos que estão em andamento. O casamento é pelo caminho idêntico do arquivo;
o Emby só é lido.

Crie uma chave de API em cada servidor (no Emby, **Configurações > Chaves de
API**; no Jellyfin, **Painel > Chaves de API**) e rode primeiro a simulação:

```bash
export EMBY_API_KEY=... JELLYFIN_API_KEY=...
./scripts/import-emby-watched.py           # só mostra o que faria
./scripts/import-emby-watched.py --apply   # grava no Jellyfin
```

Cada linha traz a decisão (`visto`, `posição`, `sem correspondência` ou
`já está igual`) e o arquivo. Itens em `sem correspondência` ainda não foram
varridos pelo Jellyfin ou mudaram de nome; rode de novo depois da varredura. A
importação é única: o que for assistido no Emby depois dela não é levado, a
menos que o script rode outra vez. Apague as duas chaves ao terminar.

Com mais de um usuário, indique `--emby-user` e `--jellyfin-user`.

## Remover o Emby

É um passo separado e explícito, fora deste procedimento: o deploy não o
executa. Só remova o serviço `emby` do `compose.yaml` e o diretório
`CONFIG_ROOT/emby` depois de decidir que não há retorno.
