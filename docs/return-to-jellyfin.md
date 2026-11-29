# Voltar para o Jellyfin

Use este procedimento quando o Jellyfin substitui outro servidor de mídia
(a stack já usou o Emby) ou quando ele é reinstalado do zero. A biblioteca em
`DATA_ROOT/library` é reaproveitada; usuários e identificadores do servidor são
novos, e por isso o Seerr e o Bazarr precisam ser religados.

No servidor, atualize o repositório e execute:

```bash
./scripts/deploy.sh
```

O deploy sobe o Jellyfin em `http://IP_DO_SERVIDOR:8096` e espera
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
import json, secrets
path = "/srv/media/config/seerr/settings.json"
settings = json.load(open(path))
settings["main"]["mediaServerType"] = 4  # servidor de mídia não configurado
settings["public"]["initialized"] = False  # reabre o assistente do Seerr
settings["sessionSecret"] = secrets.token_hex(32)  # encerra os logins abertos
json.dump(settings, open(path, "w"), indent=1, ensure_ascii=False)
PY
docker compose start seerr
```

Trocar o `sessionSecret` é o que obriga o login no Jellyfin: com uma sessão
antiga ainda válida no navegador, o assistente pula essa etapa e termina sem
religar nada (`tipo de servidor` continua `4` na conferência abaixo).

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

## Restos do Emby

O Emby não faz mais parte da stack e o deploy não remove nada sozinho. Se o
container antigo ainda existir, ele continua rodando e pode segurar a porta
`8096`. Remova-o e, depois de decidir que não há retorno, a configuração:

```bash
docker rm -f emby
rm -rf /srv/media/config/emby
```
