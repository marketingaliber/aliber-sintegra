Aliber SINTEGRA 2.5.4

- Correção no envio por e-mail: "Sem conexão com o Gmail ... Connection unexpectedly closed".
  Acontece quando a porta 465 do Gmail é bloqueada ou derrubada pelo antivírus (proteção de e-mail),
  firewall ou roteador. Agora o programa tenta sozinho a porta 587. Se a conexão cair no meio do envio,
  ele reconecta e tenta de novo.
- Se as duas portas estiverem bloqueadas, a mensagem diz o que liberar (Aliber SINTEGRA ou smtp.gmail.com).
