Aliber SINTEGRA 2.5.3

- Correção: erro "TypeError: int() argument must be ... not 'NoneType'" ao gerar. Acontecia quando uma
  entrada lançada no PDV+ tinha um item sem o número do item da nota do fornecedor (por exemplo, item
  acrescentado à mão no lançamento). Agora o arquivo é gerado normalmente; esse item fica com o código do
  fornecedor no SINTEGRA e aparece um aviso.
- Itens apagados de uma entrada deixam de ser considerados.
