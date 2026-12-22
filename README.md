<img src="src/prospectus2d/icons/logo.png" width="84" alt="Prospectus2D">

# Prospectus2D

Gratuito e de código aberto sob a [GNU GPL versão 3](LICENSE). A janela principal abre diretamente, sem conta ou conexão. A consulta de imagens de satélite é opcional e requer internet.

Aplicativo desktop em Python e Tkinter para criar seções geofísicas e mapas de uma propriedade medida, como resistividade ou velocidade sísmica.

## Instalação no Windows x64

[Baixar Prospectus2D 1.0.0 para Windows x64](https://github.com/victorjsguedes/prospectus2d/releases/download/v1.0.0/Prospectus2D-1.0.0-Setup.exe) · [Notas da versão e SHA-256](https://github.com/victorjsguedes/prospectus2d/releases/tag/v1.0.0)

Execute o instalador, leia a licença e siga as instruções. Depois, abra **Prospectus2D** pelo menu Iniciar. O instalador inclui o ambiente de execução Python.

![Seção de resistividade no Prospectus2D](docs/manual/workspace.png)

## Executar a partir do código-fonte

Use Python 3.10 ou superior com Tcl/Tk. Na pasta do repositório, abra o PowerShell e execute:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m prospectus2d
```

Depois da instalação, também é possível abrir o aplicativo com **Iniciar.cmd**. Em um ambiente Python já ativado, use `python -m pip install -e .` e `python -m prospectus2d`.

## Experimente a primeira seção

1. Em **Products → Create product**, escolha **Section** e abra [model.csv](src/prospectus2d/examples/model.csv). Os exemplos também estão em `prospectus2d/examples` na pasta de instalação. Selecione as colunas de distância, elevação e resistividade. Se desejar, inclua `topography.dat` e `boundaries.bln` da mesma pasta antes de criar a seção.
2. Explore **Axes**, **Layers**, **Levels** e **Color scale**. Para experimentar níveis personalizados, carregue [resistivity.lvl](src/prospectus2d/examples/resistivity.lvl).
3. Salve o projeto com **Ctrl+S**. Para exportar a figura ou um DXF com hachuras, use **Ctrl+E**.

## Recursos

- Importação com prévia das colunas, topografia e BLN opcionais e criação em lote.
- Interpolação linear em triangulação de Delaunay, com malha definida por número de nós ou espaçamento.
- Controle de contornos, exagero vertical, sentido do perfil, escala linear ou logarítmica e paletas LVL2.
- Projetos autocontidos `.prs` com navegação, emenda e exclusão de produtos.
- Exportação individual ou global em PNG, JPEG, TIFF, PDF, SVG, DXF, GRD e PRSMOD.

## Desenvolvimento

O código da aplicação está em `src/prospectus2d/`. Ícones e dados sintéticos acompanham o pacote instalado. As dependências, a versão e o comando de inicialização ficam em `pyproject.toml`.

Com o ambiente da instalação acima:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip wheel --no-deps --wheel-dir dist .
```

Consulte o [guia de uso](docs/guia-de-uso.md), a [arquitetura e o formato do projeto](docs/arquitetura.md) e o [guia de contribuição](CONTRIBUTING.md). Consulte também o [manual em inglês](docs/manual/Prospectus2D-1.0.0-User-Guide.md) e a [compilação para Windows](packaging/windows/README.md).

## Licença

O código próprio do Prospectus2D é distribuído sob a [GNU General Public License, versão 3](LICENSE) (GPL-3.0-only), sem garantia. O programa pode ser usado, estudado, modificado e redistribuído nos termos dessa licença. Bibliotecas, fontes e dados externos mantêm suas licenças e atribuições. Consulte os [avisos de terceiros](packaging/windows/legal/THIRD-PARTY-NOTICES.txt).
