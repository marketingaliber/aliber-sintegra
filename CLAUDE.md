# Aliber SINTEGRA

Gera o SINTEGRA (Convênio ICMS 57/95) direto do banco do PDV+ (que a Aliber chama de "Aliber Sistema")
e envia à contabilidade. Python + tkinter; instalador NSIS em `instalador/`. O dono do projeto não
programa: explique em português simples, com passo a passo, e entregue o resultado pronto.

## Versões e troca de versão
- Sem aviso de versão nova (mesmo modelo do Aliber Print). O técnico troca em Configurações >
  Escolher versão, com a senha do técnico (a mesma do Aliber Print; hash PBKDF2 em `versoes.py`).
- As versões publicadas são os arquivos `versoes/Instalar-AliberSintegra-X.Y.exe` deste repositório
  (público) e as notas `versoes/NOTAS-X.Y.md`. O app lista pela API do GitHub, baixa, confere o hash
  e roda o instalador com /S; o instalador reabre o programa no fim.
- Para publicar uma versão:
  1. Aumentar `VERSAO` em `app.py`, `VERSAO`/`VIProductVersion` em `instalador/instalador.nsi`,
     o texto do `GERAR_EXE.bat`, o LEIA-ME e o histórico do README.
  2. `makensis instalador/instalador.nsi` e mover o .exe gerado para `versoes/`.
  3. Escrever `versoes/NOTAS-X.Y.md` (português, para o técnico).
  4. Commit e push na main. Se o repositório virar privado, a troca de versão para de funcionar.
- Arquivo novo de código precisa entrar no `File` do instalador e no `--hidden-import` do GERAR_EXE.bat.

## Envio automático (2.6)
- `automatico.rodar_vigia()`: processo único (trava na porta 127.0.0.1:47913) que chama `ciclo_vigia()` a cada 5 min.
  Iniciado por: chave Run do Windows (`--automatico`), tarefa agendada de hora em hora "Aliber SINTEGRA" (schtasks,
  usuário atual) e pelo app ao abrir/salvar Configurações (`iniciar_vigia()`). Reinicia sozinho se `automatico.py`
  mudar (troca de versão). Simulação usa outra trava (47914).
- Novas tentativas: falha de envio 30 min; erro ao gerar 1 h; senha/configuração ou arquivo bloqueado 6 h
  (`_espera_apos`). Estado em `estado.json`: `auto_ultima`, `auto_proxima`, `auto_aviso`. Dia 1º só a partir das 6h.
- Mês sem nenhum XML: arquivo sem movimento (10, 11, 90) com endereço do cadastro do PDV+ (`PDV.empresa`).

## Envio alternativo pelo Google (2.6.1)
- Para antivírus/rede que derrubam o SMTP do Gmail (465 e 587, "Connection unexpectedly closed"): Google Apps Script
  instalado na conta Gmail do CLIENTE (`envio.CODIGO_SCRIPT`, chave aleatória `alt_chave` na config), implantado como
  App da Web (executar como Eu, acesso Qualquer pessoa). O app faz POST JSON em `alt_url` (o Google responde com 302
  para o resultado). Usado primeiro quando configurado; SMTP com senha de app fica de reserva.
- `envio.interceptador()` lê o emissor do certificado de smtp.gmail.com:465; se não for o Google, é o antivírus.

## Regras
- Nunca subir dados de clientes (bancos .db, SINTEGRA .TXT, XMLs, planilhas).
- Antes de publicar, regenerar o SINTEGRA de 09/2026 da Ubá Utilidades e conferir que continua
  idêntico ao validado (quando o gerador não mudou de propósito).
- Autorização válida = cStat 100 OU 150 (fora de prazo, contingência transmitida tarde): `gerar_sintegra.CSTAT_AUTORIZADA`,
  usado também em `motor_pdv.extrair_xmls`. Caso real: Praia Park 11/2026, NFC-e 6, 8, 15, 35, 39, 46.
- Advertências conhecidas e aceitas do validador: "Série inválida" no registro 61 (série numérica da
  NFC-e; o manual só prevê letras) e "Base de cálculo do ICMS" no 61R (Simples Nacional, sem ICMS).
- Uso e consumo (motor 2.6.0, pedido para a Apice/K-Chef): `--entradas-uso-consumo <pasta>` ou, no cadastro-json,
  `entradas[].uso_consumo` / `itens_uso_consumo` / `cfop` por item. CFOP 1556/2556 (sem ST) ou 1407/2407 (fornecedor
  com 5401/5403/5405/6401/6403/6404/6405), sem crédito (BC, alíquota e ICMS zerados nos 50/54). Sem marcação a saída
  é idêntica à 2.5.2 (fluxo do PDV+ não usa essas opções). O app (VERSAO 2.5.2) não mudou de comportamento.
