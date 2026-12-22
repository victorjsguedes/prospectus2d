# Guia de uso do Prospectus2D

## Projetos

Crie um projeto pelo menu Arquivo (Ctrl+N), abra um existente com Ctrl+O e
salve com Ctrl+S. A estrela no título indica alterações em memória.
O arquivo .prs contém todos os produtos, malhas, máscaras, topografias,
parâmetros, enquadramentos e a escala LVL2 carregada. Pode ser reaberto sem
os arquivos de origem. Use Salvar projeto como para criar outra cópia.
Use o seletor **Project product** para ir diretamente a uma seção, ou as setas
**Previous product** e **Next product** para percorrer a lista. Cada produto guarda
as configurações dos eixos e suas camadas em ordem de desenho.

Em **Properties → Layers**, clique no nome da camada para editar seu estilo.
A caixa à esquerda controla a visibilidade. **↑** e **↓** alteram a ordem.
**−** remove uma camada após confirmação. **+** importa uma malha GRD,
pontos, linhas, polígonos ou uma imagem georreferenciada. Em mapas com
EPSG, permite também adicionar uma única camada de satélite. Informe o
código em **Axes**. Para buscar a imagem em um mapa vazio, defina os quatro
limites dos eixos ou adicione dados visíveis.

**Products → Clone product…** cria uma cópia independente com o sufixo
**(copy)**. Para copiar apenas uma camada, clique nela com o botão direito
e escolha **Copy to…**. Os destinos têm o mesmo tipo de produto e, para
seções, a mesma convenção vertical. Mapas com EPSG conhecidos e distintos
não trocam dados espaciais. A camada de satélite consulta a área do destino
e requer EPSG nele.

Ao adicionar uma camada **Grid** pelo botão **+**, escolha **Contours**
ou **Image** abaixo do arquivo GRD. Isso vale para seções e mapas.
Em **Color scale → Font size**, ajuste o título e os números da escala
de cada grid. O tamanho em **Axes** continua controlando os eixos.

Ao importar **Polyline** de Excel (.xlsx), cada aba preenchida representa
uma linha e o nome da aba identifica a linha. No DXF, o nome vem da camada
CAD. Quando várias linhas usam essa camada, o identificador da entidade
distingue cada uma. A seleção de colunas da primeira linha vale para todas.
Se houver várias linhas, escolha uma camada por linha ou uma única camada
com todas elas. O agrupamento mantém as geometrias separadas.

Marque **ID Label** para mostrar o nome da camada em uma linha individual
ou o nome de cada linha em um grupo. Escolha a extremidade, o alinhamento,
o tamanho e a cor do texto. Em **Scatter**, use **Label color** para mudar
a cor dos valores. Ao exportar uma camada agrupada, o Excel recebe uma aba
por linha, o DXF recebe entidades separadas e as tabelas de texto incluem
uma coluna **Line ID**.

A quantidade de produtos e camadas depende da memória disponível e da complexidade dos dados.

Clique com o botão direito em uma camada para renomear, compartilhar o estilo
ou exportar apenas essa camada. Um grid aceita PRSMOD ou GRD. Pontos, linhas
e polígonos aceitam TXT, CSV, DAT, XLSX ou DXF. Imagens aceitam PNG e TIFF.
Em **Axes**, o botão direito também abre a opção de compartilhar os eixos.

**Fill opacity** controla a opacidade do preenchimento dos pontos, da cor sólida
dos polígonos e do fundo das hachuras. Em pontos, **Transparent** fixa a opacidade
do preenchimento em zero. A borda pode ficar transparente separadamente.

No menu **View**, **Apply current axes properties to…** copia os eixos aos
produtos selecionados. Limites em branco continuam automáticos. A opção
**Apply current layer properties to…** copia o estilo às camadas selecionadas
do mesmo tipo, inclusive em outros produtos.

Ao abrir outro projeto, a opção de anexar acrescenta seus produtos com as
propriedades salvas. Ctrl+S continua salvando no projeto atual.

O menu Produtos reúne criação, assistente em lote, exemplo e exclusão.
Em Excluir produtos, use Ctrl para selecionar itens separados ou Shift para
selecionar uma faixa. Confira a lista e confirme. A alteração só é gravada
no arquivo de projeto ao salvar. Os arquivos de entrada são preservados.

Na aba Eixos, Inverter sentido do perfil troca as extremidades da seção e
da topografia e mostra distâncias decrescentes da esquerda para a direita. O
Digitize e os limites do eixo usam as coordenadas originais do produto. Fonte geral usa pontos.
Na aba Layers, a espessura da topografia também usa pontos. No DXF ela
corresponde à espessura CAD padronizada mais próxima. Em Color scale da camada grid, Casas
decimais limita apenas a apresentação dos valores. Campo vazio usa a precisão
automática. Use Rótulo da escala para definir um título com a unidade
da propriedade. Deixe vazio para usar o nome da coluna de cada produto.

File → Export products reúne o produto atual, todos os produtos e uma seleção manual.
Os formatos gráficos, o DXF e o PRSMOD incluem as camadas visíveis. No
formato GRD, cada grid visível gera um arquivo. Para vários produtos em PDF,
escolha **Single file** para um documento multipágina ou **Separate files**.
**Show product name above plot** identifica o produto acima da figura.

Selecione uma camada grid para editar **Levels** e **Color scale**. Cada grid
tem seus próprios níveis, cores, linhas, rótulos, opacidade e legenda.

## Topografia, amostras e recortes

Marque **Original data points** ou **Topography** na lista para desenhar
os dados correspondentes. A camada **Original data points** aparece somente quando o produto contém amostras originais.

Para acrescentar uma topografia a uma seção, use **+ → Polyline** na
lista de camadas ou informe a topografia ao criar a seção.

**Tools → NoData from topography…** cria um BLN por arquivo selecionado.
Escolha as colunas, o sentido e o deslocamento vertical nas unidades da
elevação. O polígono conserva a faixa entre a superfície e a cópia deslocada.
Por exemplo, **Subtract offset** com 30 m preserva até 30 m abaixo da
superfície. No lote, todos recebem o mesmo deslocamento e a confirmação
indica a pasta das saídas.

Em **Tools → Assign NoData…**, escolha o produto e o grid, inclusive
se estiver oculto. Selecione uma camada de polígono e escolha o lado do
corte ou abra um BLN e confira as colunas. O BLN define o lado pelo
segundo número do cabeçalho. **Retain data inside** (0) preserva os dados
internos. **Retain data outside** (1) preserva os externos.
**Preview** mostra o corte sem alterar o grid. **Apply cut** confirma a
mudança e **Discard** descarta a prévia. Salve o projeto para manter o corte.

## Digitalizar coordenadas

Abra uma seção ou mapa e escolha **Tools → Digitize…**. Clique no gráfico para
registrar X (distância), Y (elevação) e Z (propriedade interpolada na malha).
A captura usa o grid visível mais alto na lista. Sem grid visível, Z é NaN. Em regiões NoData, X e Y continuam disponíveis; Z fica vazio na exportação.
TXT, CSV e Excel incluem Z. O BLN usa somente X e Y para delimitar o polígono. Ctrl+Z desfaz o último ponto; na lista,
selecione uma ou mais linhas e pressione Delete para retirar esses pontos.
O X vermelho acompanha a lista, inclusive depois de ampliar o gráfico.

**Add as layer** cria as camadas marcadas. **Scatter** requer um ponto,
**Polyline** dois e **Polygon** três. O fechamento automático afeta apenas
o polígono. **Assign NoData** usa esse polígono diretamente no grid escolhido.
Ao salvar um BLN, escolha o lado a preservar antes da gravação.

**Save as…** grava TXT tabulado, CSV, Excel (.xlsx) ou um polígono NoData
BLN. Para um BLN, marque pelo menos três vértices que delimitem uma área sem
cruzamentos. Se preciso, o aplicativo repete o primeiro vértice no arquivo
e informa o fechamento na confirmação. Com o perfil invertido, o BLN usa
as distâncias originais do produto para permitir sua reimportação.
A lista de pontos é salva separadamente do projeto.

## Assistente em lote

Escolha **Sections** ou **Maps** e selecione os arquivos de dados ou a pasta
do lote. Dentro dessa pasta, **data** é obrigatória e **boundaries** recebe
os polígonos BLN opcionais. Para seções, **topo** recebe as topografias
opcionais. Mapas usam apenas data e boundaries. O prefixo antes do primeiro
sublinhado associa os arquivos de cada produto. Os parâmetros de malha,
colunas e limites de Z são aplicados a todo o lote.

## Criar um produto

**Products → Create empty product…** pede tipo e nome. Em **Create product…**,
clicar em **Create** sem arquivos também permite criar um produto vazio,
inclusive um mapa com EPSG. Produtos vazios começam sem camadas. Sem nome,
recebem **New map** ou **New section** e um número quando necessário.

Com dados, **Product name** substitui o nome do arquivo. Para acrescentar
as camadas a um produto do mesmo tipo, marque **Add to existing product**.
O destino mantém o nome. Se apenas um dos mapas tiver EPSG, o aplicativo
usa esse código e verifica as coordenadas. Códigos diferentes impedem a
inclusão. O aplicativo não reprojeta nem duplica a camada de satélite.

Na figura de **Extract profiles…**, **Turn profiles into products…** gera
uma seção por perfil. Cada curva vira uma linha com o nome do grid de origem.
A linha segue os eixos do gráfico, inclusive em perfis verticais.

Em **Products → Create product…**, marque **Section** ou **Map** e selecione
o arquivo **Data**. Para seções, associe distância, elevação e propriedade.
Para mapas, associe X, Y e propriedade. Ambos aceitam um BLN opcional.
A topografia está disponível para seções.

Escolha **Contours** para curvas e faixas, ou **Image** para
colorir os nós de acordo com a amplitude ou propriedade. Na imagem, cada
amostra ocupa uma célula centrada no nó, com NoData transparente. Para um
radargrama com amostragem regular, informe o número de traços e de amostras
verticais para conservar a resolução de aquisição. A paleta gray está
disponível em Levels. A escolha da representação é independente do **Gridding method**. Em **Grid Z
limits**, **None** deixa o Z interpolado sem limite adicional, **Use data
limits** limita o grid aos extremos medidos, e **Custom** limita o grid aos
extremos informados. Esses limites afetam os valores do grid e preservam as
amostras. O método linear produz NoData fora do envoltório convexo.

O seletor identifica cada produto por número, tipo e nome. O tipo fica salvo
em PRS e PRSMOD. O GRD exige a escolha do tipo na importação. O PRSMOD recupera o tipo salvo.
O Prospectus2D 1.0.0 abre projetos de esquema 9 e produtos PRSMOD de formato 1 com esquema 9.

Na criação individual ou em lote, escolha elevação ou profundidade para as seções.
Em profundidade, Y é armazenado como −|Y| nos dados, na topografia e nos polígonos.
A prévia individual usa proporção 1:1. Com dados, a escala horizontal é logarítmica
quando todos os valores da propriedade são positivos e o máximo é pelo menos 100 vezes o mínimo.
Nos demais casos, a escala é linear. Essa escolha afeta somente a prévia.
O mosaico pode reunir seções e mapas. A proporcionalidade global e a aritmética entre malhas respeitam o tipo do produto. Transform e Assign NoData aceitam ambos.

## Dados e topografia

Ao selecionar um arquivo, confira a prévia, o separador e a opção de cabeçalho.
A coluna Linha identifica o registro no arquivo original. Marque o cabeçalho
para usar a primeira linha como nomes. Desmarque para incluí-la nos dados.
Associe distância, elevação e propriedade no produto e distância e elevação na
topografia. Nos limites BLN, associe as duas coordenadas dos vértices e os
campos de contagem e flag do descritor de cada bloco. A posição das colunas
é independente em cada arquivo. O botão Colunas permite rever a escolha.
As demais colunas são ignoradas. Coordenadas devem
usar o mesmo referencial. Com cabeçalho, o título da terceira coluna aparece
na escala de cor. A linha preta conecta as cotas por distância crescente.

Os arquivos podem ter qualquer extensão. Use separador consistente por
arquivo (espaço, tabulação, vírgula ou ponto e vírgula), com ou sem cabeçalho.
Vírgula decimal é aceita com espaço, tabulação ou ponto e vírgula. Linhas em
branco e linhas iniciadas com # são ignoradas. UTF-8 e Windows-1252 são aceitos.
Quando várias linhas têm exatamente o mesmo X e Y e valores diferentes da propriedade, a interpolação usa a média aritmética de todas as linhas nessa posição. **Products → View product info** informa quantas posições tiveram valores consolidados. Nesses produtos, **Export original data points** recupera as linhas originais, inclusive as medições coincidentes.

## Malha e recorte

Ao confirmar as colunas, a sugestão usa 100 nós no eixo de maior extensão
e ajusta a quantidade no outro para aproximar os espaçamentos. A geometria
pode ser editada. Em lote, a sugestão automática é calculada para cada arquivo.
Com contagem de nós, os extremos coincidem com os extremos dos dados. Com
espaçamento manual, o último nó pode ultrapassar o extremo para manter o passo.

- **Linear interpolation on a Delaunay triangulation** interpola dentro de
  cada triângulo. Fora do envoltório convexo, o resultado é NoData.
- **Ordinary point kriging (linear variogram)** usa krigagem ordinária pontual,
  variograma linear isotrópico, sem efeito pepita e sem deriva.
- **Minimum curvature (thin-plate spline)** usa uma spline de placa fina
  sem suavização, com termo afim. É uma formulação de energia de flexão
  mínima.

Krigagem e placa fina estimam até os limites da malha. Ambas usam todas as
posições até 1.024 locais distintos e as 64 posições mais próximas de cada
nó acima desse tamanho. Nesse caso a placa fina é local. Use BLN para delimitar
a área de interesse. **Grid Z limits** atua sobre os valores estimados.

Cada bloco BLN começa com a contagem de vértices e a flag, seguidas de um
nome opcional. Feche cada polígono repetindo o primeiro vértice no final.
A flag 0 conserva o interior. A flag 1 remove o interior. Para múltiplos
blocos, a seção reúne os interiores de flag 0 e subtrai os de flag 1.
Também lê ilhas no formato BLN composto.

## Eixos e contornos

O exagero vertical começa em 1. Com a mesma unidade em X e Y, uma unidade
em cada eixo ocupa o mesmo comprimento na tela e na figura exportada.
O fator 2 dobra a dimensão vertical exibida. Cada eixo pode ser ocultado
com seus ticks e rótulo. A grade tem controle próprio. Em Levels da camada grid, **Simple** e **Logarithmic** permitem escolher mapa de cor, preenchimento, linhas e rótulos.

## Cores e níveis

Escolha **Advanced** em **Level method** para carregar um arquivo LVL2 ou LVL3.
As linhas, cores e rótulos seguem o conteúdo do arquivo. Selecione **Simple**
no mesmo menu para voltar à escala simples. Em **Color scale** da camada grid, ajuste
visibilidade, rótulo, posição, tamanho e casas decimais da legenda.

Cada nível inicia uma faixa. Valores abaixo do primeiro ficam sem preenchimento,
e valores acima do último recebem a última cor. Para uma barra de escala que
cubra todos os dados, inclua níveis nos extremos da propriedade.

Em **Tools → Create level file…**, escolha LVL2 ou LVL3 para salvar, ou abra um arquivo para editar seus níveis. No LVL3, a opacidade do preenchimento e da linha é independente por nível (0 a 255). O editor conserva os parâmetros de padrão ao regravar no mesmo formato.

O leitor usa a cor de primeiro plano para a
faixa e representa linhas e rótulos simples. Hachuras e texturas decorativas não são reproduzidas. Cores nomeadas seguem a tabela do Matplotlib. A notação RGB explícita é portável entre computadores.

## Exportação da vista atual

A janela File → Export products reúne PNG, JPEG, TIFF, PDF, SVG, DXF, GRD e PRSMOD. A figura
mantém o enquadramento, a proporção, o zoom e as camadas visíveis. Escolha
o DPI para definir a resolução da imagem. PNG e TIFF aceitam transparência.
JPEG usa fundo opaco. PDF e SVG conservam os vetores e permitem transparência.

O DXF R2010 usa entidades HATCH sólidas com cores RGB e contornos internos
para representar vazios. Preenchimento, isolinhas, topografia, eixos, grade e
escala ficam em camadas próprias conforme a vista. As geometrias da seção
são gravadas em blocos nas coordenadas originais de distância e elevação.
A inserção dos blocos aplica o exagero vertical em relação à cota mínima da
vista. Para medir diretamente no espaço do desenho, exporte com exagero 1×.
O DXF é vetorial e utiliza o fundo da área de desenho do CAD.

## Escala global e mosaicos

Em **Levels → Simple**, selecione os extremos do produto atual, de todos os
produtos do projeto ou informados manualmente. Escolha o intervalo aditivo
ou o número de faixas (1 a 500). **Logarithmic** usa extremos manuais
positivos e uma quantidade configurável de 1 a 500 faixas em progressão geométrica (16 por padrão).

Em **Axes → Global proportionality**, o produto selecionado passa a usar a
amplitude de referência do projeto, centrada na seção.

Isso vale também para células do mosaico e usa os produtos do mesmo tipo.
O enquadramento comum suspende o zoom individual. Ao desmarcar a opção,
cada produto recupera seu enquadramento anterior.

Em **View → Product mosaic…**, informe linhas e colunas, selecione os produtos
e atribua uma célula a cada um. A linha 1 fica no topo, e a coluna 1, à
esquerda. Cada célula mostra o nome do produto. Com escala global, manual ou
LVL2 equivalentes entre os produtos e **Show color scale** ativo, uma única legenda horizontal aparece
abaixo de todas as células. Com escala por produto, cada célula tem sua legenda. **Export
mosaic…** salva a figura inteira em PNG, JPEG ou PDF de uma página.

## Combinar grids

Em **Products → Merge products…**, adicione os produtos na ordem desejada.
Para cada produto com vários grids visíveis, escolha uma camada. Combine mapas
no mesmo sistema de coordenadas ou seções que compartilhem a referência de
distância e o tipo de coordenada vertical. Confira as unidades e o EPSG.

A geometria inicial cobre os grids de entrada e usa o menor espaçamento por eixo.
Escolha uma entrada para copiar sua geometria ou edite limites e densidade.
Quando o intervalo não divide a extensão, o programa ajusta o passo para
preservar os dois extremos. Confira os valores efetivos sob os campos.

Use **Nearest neighbor**, **Bilinear interpolation** ou **Cubic convolution**.
A convolução cúbica usa interpolação linear nas bordas sem vizinhos suficientes.
Em sobreposições, escolha média, primeiro, último, mínimo, máximo ou soma.
**First** e **Last** respeitam a ordem da lista. O cálculo ignora contribuições
NoData. Nós sem nenhum valor válido ficam mascarados. Informe o nome e confirme
para adicionar o produto ao projeto.

## Transformar e renomear produtos

Em **Tools → Transform…**, selecione um produto. **Offset** soma os valores
informados às distâncias X e elevações Y. **Mirror X** reflete as distâncias
em torno da coordenada X indicada. **Mirror Y** reflete as elevações em
torno da coordenada Y indicada. A janela sugere o centro do eixo, que pode
ser substituído, por exemplo, por zero. A transformação move juntos malha,
máscara, topografia e amostras e preserva os valores da propriedade.

Em **Products → Rename product…**, escolha o produto e digite o novo nome. Ele
passa a aparecer no seletor, nos próximos mosaicos e nas exportações em lote.
Salve o projeto para conservar os novos nomes, transformações e opções de escala.

## Produtos individuais e interoperabilidade

**File → Export products…** permite exportar o produto atual, todos ou apenas os
marcados em **Selected products**. No lote, cada produto recebe seu arquivo e
uma única janela confirma a conclusão. **GRD** grava as propriedades nos nós
da malha, coordenadas e NoData. **PRSMOD** inclui também a apresentação
editável, a topografia, os dados originais disponíveis e uma prévia PNG.

**Products → Import product…** acrescenta arquivos GRD e PRSMOD ao projeto
atual. **Products → View product info…** mostra separadamente as estatísticas
das linhas de origem, da malha e o método de interpolação. Campos sem
histórico disponível mostram um travessão.

Para implementar um leitor externo, consulte [o formato PRSMOD](formato-prsmod.md).


## Grid math

Em **Tools → Grid math…**, **Gradient** calcula a derivada vertical da
propriedade por unidade de elevação. **Bottom to top** segue a elevação
crescente; **Top to bottom** inverte o sinal. Nos extremos de cada trecho
válido, o cálculo usa a diferença com o vizinho disponível.

Em **Arithmetic**, escolha o produto de `a` em **Change product…** e use **+**
para adicionar variáveis. Selecione a **Master grid** e digite uma fórmula,
por exemplo `a/3 + 2*b + c**0.5`. As coordenadas de distância e elevação
devem usar a mesma origem e unidade. O resultado usa os nós da malha mestra.
As demais malhas são reamostradas por interpolação bilinear. Fora da cobertura
de uma variável usada, em áreas NoData ou onde a fórmula é indefinida, o nó
fica como NoData. O produto calculado entra no projeto e pode ser salvo ou
exportado como os demais.

Em Grid math, preencha **Result product name** ou deixe o campo vazio para usar
o nome automático. O botão de malha com sinal de soma abre a mesma janela.

## Exportar pontos e concatenar perfis

**Products → Export original data points…** exporta as posições amostrais
distintas e os valores originais vinculados a elas. Escolha TXT tabulado,
CSV ou XLSX. Ao combinar vários produtos, TXT e CSV empilham as linhas sob
um único cabeçalho x, y, z. No XLSX, cada produto ocupa uma aba. Produtos
sem posições amostrais, como grids importados de GRD, são identificados antes
da exportação. Para produtos com apenas X e Y, escolha exportar a
coluna Z em branco ou recuperar os valores medidos do arquivo de dados
original. A recuperação exige as mesmas posições, em qualquer ordem, e vale
para essa exportação.

Em **Products → Concatenate products…**, selecione as seções, ajuste a ordem
e dê um nome ao resultado. As distâncias e elevações mantêm as coordenadas
do projeto; por isso, escolha perfis com origem e unidades compatíveis.
O grid reúne as coordenadas dos nós, usa interpolação bilinear dentro das
malhas de resoluções diferentes e calcula a média das contribuições válidas.
Lacunas ficam como NoData. A saída pode ter espaçamento irregular quando
as geometrias diferem. O formato PRSMOD preserva esses eixos.

**Tools → Concatenate topography…** usa as topografias na ordem selecionada,
organiza o perfil por distância e calcula a elevação média entre observações
com a mesma distância. Anexe a linha a um produto do projeto ou salve em
TXT, CSV, XLSX ou DXF (polilinha 2D).


Em **Import product**, confirme o tipo (**Section** ou **Map**) e a
representação (**Contours** ou **Image**) para cada arquivo. Para PRSMOD,
a escolha inicial reflete a representação salva.

Em **Levels → Lines and labels**, **Level colors** usa a paleta de níveis
(ou as cores das linhas do LVL2); **Flat color** abre a opção de escolher
uma cor única. O preenchimento é independente. **Label decimals (max.)**
limita os decimais nas isolinhas, de 0 a 15. O campo vazio usa a precisão
automática. A legenda de cores conserva seu próprio controle.

Em **Axes**, cada eixo tem ângulo próprio para os números das marcações.
Mapas mostram marcações nos quatro lados e mantêm os títulos dos eixos
embaixo e à esquerda. Seções mostram apenas os eixos inferior e esquerdo.
Ambos exibem as coordenadas por extenso.

Em **Create product**, ao confirmar as colunas dos dados, os campos de
limite Z recebem o mínimo e o máximo da propriedade selecionada e permitem
edição em **Custom**. Ao editar a contagem de nós, o espaçamento acompanha
a extensão dos dados. Ao editar o espaçamento, a contagem usa intervalos
inteiros suficientes para cobrir a extensão, mesmo quando o último nó passa do extremo.
