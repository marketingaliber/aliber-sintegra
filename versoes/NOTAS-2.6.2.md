Aliber SINTEGRA 2.6.2 — NFC-e em contingência

- Correção: NFC-e emitida em contingência (offline) e transmitida à SEFAZ depois do prazo recebe o código 150
  ("Autorizado o uso da NF-e, autorização fora de prazo"). O programa só aceitava o código 100 e deixava essas
  notas fora do SINTEGRA, do relatório Excel e do zip de XMLs. A conferência com o banco do PDV+ dava divergência,
  o que também bloqueava o envio automático. Agora as notas com código 150 entram normalmente.
- Caso real: Praia Park, 11/2026, NFC-e 6, 8, 15, 35, 39 e 46 (R$ 126,00).
- Depois de atualizar, gere e envie de novo à contabilidade os meses que tiveram NFC-e em contingência.
