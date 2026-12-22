# Contribuir com o Prospectus2D

Instale o projeto em modo editável seguindo o [README](README.md). Faça as mudanças no pacote `src/prospectus2d/`. As contribuições ao código seguem a GNU GPL versão 3.

1. Crie uma branch para a alteração.
2. Para mudanças na importação, interpolação, persistência ou exportação, inclua um caso sintético que reproduza o comportamento esperado.
3. Execute `python -m unittest discover -s tests -v` no ambiente instalado. Os testes de interface exigem Tk e uma sessão gráfica.
4. Para mudanças na distribuição, construa o wheel e confira a execução do exemplo sintético a partir do pacote instalado.
5. Descreva no pull request o efeito para o usuário e como você o verificou. Atualize o guia de uso quando a operação do aplicativo mudar.

Use `dados-locais/` para dados de campo privados durante o desenvolvimento. Inclua somente dados autorizados nos exemplos versionados.
