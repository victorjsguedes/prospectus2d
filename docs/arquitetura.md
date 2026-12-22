# Arquitetura

O fluxo de uma seção começa com a escolha das colunas, passa pelo cálculo da malha e termina em uma figura Matplotlib. A interface, o arquivo de projeto e a exportação trabalham com a mesma representação da seção.

| Módulo em `src/prospectus2d/` | Responsabilidade |
| --- | --- |
| `app.py` | Janela principal, comandos do projeto, seleção do modelo e aplicação das propriedades. |
| `dialogos.py` | Prévia de importação, seleção de modelos e opções de exportação. |
| `preleitura.py` | Amostragem, separadores, cabeçalho e mapeamento de colunas. |
| `dados.py` | Leitura da topografia, BLN e LVL2, triangulação, interpolação e máscara. |
| `projeto.py` | Estado dos modelos, agrupamento em lote, emenda, exclusão e persistência. |
| `grafico.py` | Eixos, orientação, níveis, legendas e contornos. |
| `exportacao.py` | Exportação de uma figura ou do conjunto de modelos. |
| `cad.py` | Conversão dos elementos visíveis em entidades DXF. |

## Arquivo de projeto

O arquivo `.prs` é um ZIP. O manifesto `projeto.json` registra a versão do formato, o modelo ativo, as propriedades e os níveis da paleta de cada modelo. Para cada modelo o arquivo guarda vetores X e Y, topografia, valores interpolados e máscara em matrizes NumPy. A reabertura utiliza essas matrizes diretamente.

O leitor aceita os formatos 1 a 9. O formato 9 registra o tipo de cada produto (section ou map). O formato 8 guarda as quatro abas de propriedades e a paleta por modelo. O formato 7 acrescenta valores amostrados e metadados de origem. A partir do formato 6 o aplicativo guarda os limites do eixo X nas coordenadas do modelo, o modo de proporcionalidade e a configuração das faixas de contorno. O formato atual preserva as posições das amostras de novas importações e a visibilidade das camadas de cada modelo. A versão do pacote Python evolui independentemente da versão desse formato.

## Como estender

- Para adicionar uma propriedade visual, defina o padrão em `grafico.DEFAULTS`, acrescente o controle em `App.controls` e aplique-o em `grafico.draw`. Inclua a chave em `projeto.LOCAL` quando a propriedade pertencer a um modelo específico.
- Para mudar a persistência, verifique leitura de projetos anteriores, salvamento, reabertura e emenda. Preserve o salvamento manual e a substituição do arquivo somente após gravar o conteúdo completo.
- Para alterar o desenho, confira a vista no Tkinter e as exportações. A exportação DXF possui um renderizador próprio para hachuras, curvas e textos.
