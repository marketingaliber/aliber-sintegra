# Aliber SINTEGRA — kit de integração (K-Chef / K-Tech)

Motor que gera o arquivo **SINTEGRA** (Convênio ICMS 57/95, layout do Validador SINTEGRA) a partir dos
**XMLs autorizados** de NF-e (modelo 55) e NFC-e (modelo 65) de um mês, e o **relatório Excel** de entradas e saídas.
É o mesmo motor do Aliber SINTEGRA usado pelos clientes do PDV+ (versão do motor: **2.5.2**), com arquivos já
aceitos no validador oficial e pela contabilidade.

O sistema integrador (K-Chef) só precisa **chamar um programa de linha de comando** com as pastas de XML e alguns
dados da empresa, e ler o resultado num arquivo JSON. Não há banco de dados nem tela.

## Arquivos

| Arquivo | Para quê |
|---|---|
| `gerar_sintegra.py` | Gera o `.TXT` do SINTEGRA e o JSON de resultado. Só usa a biblioteca padrão do Python. |
| `relatorio_excel.py` | Gera o relatório `.xlsx` (Resumo, Entradas, Itens Entradas, Saídas, Itens Saídas). Precisa de `openpyxl`. Usa o `gerar_sintegra.py` (mesma pasta). |
| `GERAR_EXE_MOTOR.bat` | Gera `gerar_sintegra.exe` e `relatorio_excel.exe` num Windows com Python, para rodar sem Python instalado. |
| `exemplos/cadastro-exemplo.json` | Exemplo do cadastro opcional (dados fictícios). |
| `exemplos/resultado-exemplo.json` | Exemplo do JSON de resultado (dados fictícios). |

Requisitos: Python 3.10+ (ou os `.exe`). Testado em Windows e Linux.

## 1. Gerar o SINTEGRA

```
gerar_sintegra.exe --entradas "C:\KChef\XML\Entradas\2026-10" --saidas "C:\KChef\XML\Saidas\2026-10" ^
  --periodo 2026-10 --telefone 32999990000 ^
  --cadastro-json "C:\KChef\Sintegra\cadastro-2026-10.json" ^
  --saida-dir "C:\KChef\Sintegra\2026-10" --json-saida "C:\KChef\Sintegra\2026-10\resultado.json"
```
(com Python: `python gerar_sintegra.py ...` com os mesmos parâmetros)

**Entradas (XML):**
- `--entradas`: pasta ou `.zip` com os XMLs das **NF-e de compra** do mês (as notas lançadas no estoque).
- `--saidas`: pasta ou `.zip` com os XMLs de **NFC-e e NF-e emitidas** e os **eventos de cancelamento**
  (`procEventoNFe`, tpEvento 110111). Subpastas são lidas; a organização não importa.
- Os XMLs devem ser os autorizados (`nfeProc`, com `protNFe`). NF-e de entrada com **assinatura alterada** não
  importa: o motor lê só os dados.

**Dados da empresa:** CNPJ, IE, razão social e endereço são lidos dos próprios XMLs. Obrigatório só o
`--telefone` (DDD + número). Opcionais: `--cnpj --ie --razao --uf --municipio --logradouro --numero
--complemento --bairro --cep --contato --fax`.

**Outras opções:** `--finalidade 1` (normal, padrão), `2` (retificação total), `5` (retificação aditiva);
`--data-entrada emissao|lancamento` (data do registro 50 das entradas; `lancamento` usa `data_lancamento` do
cadastro); `--cfop-json arquivo.json` para trocar a conversão de CFOP de entrada, ex.: `{"6401": "2102"}`.

**Saídas:**
- `SINTEGRA-<CNPJ>-<AAAA>-<MM>.TXT` em `--saida-dir` (ASCII, linhas terminadas em CRLF).
- `--json-saida`: resultado com `arquivo`, `registros` (quantidade por registro), `documentos`, `valores`,
  `info`, `avisos`, `erros` e `codigo` (veja `exemplos/resultado-exemplo.json`).
- Código de saída do programa: **0** = gerado sem erro; **1** = gerado, mas com erro de conferência (não enviar à
  contabilidade sem verificar); **2** = parâmetros inválidos.
  Mostre `avisos` ao usuário (ex.: nota com IPI, item sem ICMS, nota de outro CNPJ); `erros` bloqueiam o envio.

## 2. Cadastro opcional (`--cadastro-json`)

Sem ele, o motor usa só os XMLs e funciona, mas:
- nos registros 54/75 das **entradas** sai o **código do fornecedor**, não o código do produto no K-Chef;
- não há registro **88** (código de barras EAN) para produtos que não trazem EAN no XML;
- NFC-e canceladas só são reconhecidas se o evento de cancelamento estiver nas pastas.

Com ele, o K-Chef informa (todos os blocos são opcionais):
```json
{
  "empresa":    {"razao": "...", "ie": "...", "fone": "..."},
  "produtos":   [{"codigo": "205", "descricao": "REFRIGERANTE LATA 350ML", "ncm": "22021000",
                  "unidade": "UN", "eans": ["7894900011517"]}],
  "entradas":   [{"chave": "<44 dígitos da NF-e de compra>", "data_lancamento": "2026-10-05",
                  "itens": {"1": "310", "2": "205"}}],
  "canceladas": ["<chave de NFC-e/NF-e cancelada>"]
}
```
- `produtos`: cadastro do K-Chef (código próprio, descrição, NCM, unidade, EANs válidos). Basta mandar os
  produtos que aparecem nas notas do mês.
- `entradas.itens`: liga o **número do item na NF-e do fornecedor** (`det/@nItem`) ao **código do produto no
  K-Chef**, como ficou no lançamento da nota.
- `canceladas`: chaves de documentos cancelados (complementa os eventos de cancelamento).
- Arquivo em UTF-8.

## 3. Relatório Excel (opcional)

```
relatorio_excel.exe --entradas "C:\...\Entradas\2026-10" --saidas "C:\...\Saidas\2026-10" --periodo 2026-10 ^
  --razao "RESTAURANTE EXEMPLO LTDA" --cnpj 98765432000188 --cadastro-json "C:\...\cadastro-2026-10.json" ^
  --saida "C:\KChef\Sintegra\2026-10\RELATORIO-98765432000188-2026-10.xlsx"
```
As fórmulas são calculadas quando o Excel abre o arquivo.

## 4. O que o motor faz e não faz

- Registros gerados: **10, 11, 50, 53, 54, 61, 61R, 75, 88, 90**. Não gera 51 (IPI), 60 (ECF), 70, 74 (inventário).
- NFC-e vão nos registros **61/61R** (resumo por dia e por item); canceladas entram na faixa de numeração do dia,
  sem valor. NF-e de entrada e de saída vão nos **50/53/54**.
- CFOP de entrada é convertido a partir do CFOP do fornecedor (ex.: 5102→1102, 6102→2102, 6401→2403);
  troque com `--cfop-json` se a contabilidade pedir outro.
- Diferenças de centavos entre a soma dos itens e o total da nota (rateio de taxa de serviço/desconto) são
  ajustadas pelo total da nota (`vNF`).
- Endereço sem número: o complemento do registro 11 sai como "SN" (exigência do validador).
- O registro **88** sai no formato **88EAN**, validado em **Minas Gerais**. Para empresas de outros estados,
  confirme com a contabilidade se ele é exigido.
- Advertências esperadas no validador (não são erros e o arquivo é aceito): "Série inválida" nos registros 61
  (a série da NFC-e é numérica e o manual prevê letra) e "Base de cálculo do ICMS" nos 61R de empresas do
  Simples Nacional (sem ICMS).

## Suporte

Aliber Informática / Sistemas (Ubá-MG). Código-fonte: github.com/marketingaliber/aliber-sintegra.
