# Intercâmbio de modelos Prospectus2D

Um arquivo `.prsmod` é um ZIP padrão com um modelo editável. Para exibir a
aparência exata imediatamente, leia `preview.png`. Para editar ou redesenhar,
leia `projeto.json` (JSON UTF-8) e as matrizes NPY. A identificação é
`format = "Prospectus2D model"`, `format_version = 1`, `version = 9`.
A representação fica em `models[0].representation` (`image` ou `contours`, padrão para arquivos anteriores). O método fica em `models[0].interpolation`. O campo `models[0].kind` registra `section` ou `map`. Em seções, o campo opcional `models[0].depth` indica profundidade quando verdadeiro. O padrão é elevação. O projeto completo usa a extensão `.prs` e pode ter vários modelos.

| Entrada | Conteúdo |
|---|---|
| `0/x.npy`, `0/y.npy` | Coordenadas X e Y crescentes dos nós. |
| `0/z.npy`, `0/mask.npy` | Matrizes [linha Y, coluna X]. True na máscara significa NoData. |
| `0/topo.npy` | Pares distância/elevação da topografia. Pode ter zero linhas. |
| `0/samples.npy`, `0/sample_values.npy` | Opcionais. Coordenadas XY distintas e vetor Z correspondente usado na interpolação. |
| `0/source_xyz.npy` | Opcional. Linhas XYZ originais quando a interpolação consolidou valores diferentes na mesma posição. |
| `preview.png` | Renderização com enquadramento, contornos, rótulos e legenda. |

O manifesto tem um único item em `models`. Contém nome, propriedade,
contagem de locais distintos, recorte, opções locais e zoom. `source_stats`
guarda contagem, mínimo, máximo e média dos valores das linhas de entrada,
antes de consolidar posições repetidas. `interpolation` registra o método,
quando conhecido. Campos desconhecidos podem ser nulos ou ausentes.

`display.options` contém as propriedades do modelo usadas
na exportação. `display.title` contém o título opcional da figura. A lista `models[0].levels` guarda a paleta do modelo. A visualização inclui modo de escala, mapa de cores, limites, intervalos,
camadas, inversão de X e exagero vertical. `display.xlim` e `display.ylim`
são limites orientados da vista; `axes_rect` é [esquerda, base, largura,
altura] em frações da figura. `figure_inches` e `dpi` registram seu tamanho.
`display.value_range` e `display.spans` recuperam a escala e a
proporcionalidade globais quando derivadas de outros modelos. Quando os
contornos são desenhados, `contour_levels` e `color_limits` registram
seus valores efetivos. A lista `levels` contém os níveis LVL2 com cores,
larguras, estilos e sinalizadores de rótulo. As cores RGB/RGBA usam 0 a 1.
O vetor de eixos e a matriz de propriedades permanecem em coordenadas físicas,
inclusive quando a visualização inverte o perfil.

Exemplo mínimo de leitura em Python:

```python
from io import BytesIO
import json
from zipfile import ZipFile
import numpy as np

with ZipFile("linha.prsmod") as archive:
    meta = json.loads(archive.read("projeto.json"))
    assert (meta["format"], meta["format_version"]) == ("Prospectus2D model", 1)
    def array(name):
        return np.load(BytesIO(archive.read(f"0/{name}.npy")), allow_pickle=False)
    x, y = array("x"), array("y")
    z = np.ma.array(array("z"), mask=array("mask"))
    options = meta["display"]["options"]
```

Em **Products → Import product**, cada PRSMOD traz suas propriedades e sua paleta. O GRD leva somente eixos, valores e NoData. O leitor
aceita DSAA (texto), DSBB e DSRB (binários). A gravação GRD padrão usa DSRB.
A importação usa a malha retangular alinhada aos eixos, sem reaplicar falhas,
interpolação ou projeções cartográficas.

