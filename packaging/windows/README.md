# Prospectus2D para Windows x64

Use Python 3.12 x64 com Tcl/Tk e metadados do Conda, MinGW64 e Inno Setup 6. O arquivo requirements-build.txt fixa as versões usadas na compilação. Para montar um ambiente a partir do Python 3.12 ativo, execute na raiz do projeto em PowerShell.

```powershell
python -m venv .venv-build
$python = (Resolve-Path .\.venv-build\Scripts\python.exe).Path
& $python -m pip install -r packaging\windows\requirements-build.txt
$env:PYTHONPATH = "$PWD\src"
& $python -m unittest discover -s tests -v
.\packaging\windows\build.ps1 -Python $python -PreflightOnly
.\packaging\windows\build.ps1 -Python $python
```

Para recompilar, abra **Gerar instalador.cmd** na raiz. O atalho usa primeiro .venv-build e busca o ambiente local P2DBuild se necessário. Para selecionar outro ambiente, arraste seu python.exe sobre o atalho. Use `& ".\Gerar instalador.cmd" --check` para verificar o ambiente sem compilar. Ao concluir a compilação, o terminal mostra o caminho do instalador e o SHA-256. A instalação exige o aceite do arquivo LICENSE (GNU GPLv3) e usa a identidade visual de src/prospectus2d/icons e as imagens wizard de packaging/windows. Para outra instalação do Inno Setup, passe -ISCC ao script PowerShell.

Cada execução usa uma subpasta inédita de dist/Prospectus2D-<versão>. O instalador usa identificador, pasta e atalhos próprios. O script verifica dependências, recursos, inicialização da janela, licenças e hashes. A pasta standalone precisa permanecer completa.

## Antes de distribuir

Confira as licenças e os fontes das bibliotecas nativas presentes na compilação, inclusive FreeXL e SpatiaLite. Atualize o inventário em legal e seu SHA256SUMS.txt se houver alterações. Teste instalação e desinstalação em Windows isolado, inicialização sem rede, projetos e exportações. Disponibilize junto ao instalador o código-fonte correspondente à mesma revisão, incluindo scripts de compilação, recursos e materiais de terceiros aplicáveis.
