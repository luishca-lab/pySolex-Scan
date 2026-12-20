# pySolex-Scan
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25459980.svg)](https://doi.org/10.5281/zenodo.25459980)
<img src="pySolex_Scan.png" width="128" alt="pySolex-Scan icon">

Varredura automática do espectroheliógrafo **Sol'Ex** em forma de script para o **SharpCap** (IronPython),
pensada para montagens com **velocidades fixas**, como o **OnStep**.

Interface em **English · Português · Français · Italiano** (seletor de idioma na própria janela).

Duas versões:

| Arquivo | Para quem |
|---|---|
| `pySolex_Scan.py` | Quem captura com o **SharpCap Pro**: o script controla câmera **e** montagem |
| `pySolex_Scan_standalone.py` | Quem captura com **outro programa** (FireCapture, ASICap, SharpCap sem scripting…): controla só a **montagem** (ASCOM) e confere os SER gravados |

## O que o programa faz

| Função | Descrição |
|---|---|
| **1) Planejar** | Grava ~3 s com a ROI atual, mede a taxa de quadros real, calcula a velocidade ideal (1 pixel por quadro), escolhe a maior **velocidade fixa da montagem** que não a ultrapassa e ajusta o limite de quadros do SharpCap |
| **2) Varrer AR+ / AR−** | Inicia a gravação SER e move a montagem em AR: **AR+ = a favor** do movimento aparente do Sol, **AR− = contra** |
| **PARAR** | Para montagem e gravação, grava os dados no cabeçalho SER e **confere no próprio filme** se a velocidade real bateu com a planejada |
| **Sequência** | N varreduras automáticas: **alternando** o sentido, **sempre a favor** ou **sempre contra** o movimento aparente (nos modos de sentido único a montagem volta sem gravar, na "velocidade de retorno") |
| **Setas** | Centragem do Sol (N/S/L/O) com velocidade configurável |

As efemérides solares (diâmetro aparente, declinação, ângulo P e B0) são calculadas internamente (Meeus).

## Requisitos
- SharpCap 4.x **Pro** (scripting)
- Montagem conectada ao SharpCap (ASCOM; testado com OnStep)
- Câmera monocromática compatível com o SharpCap

## Instalação
1. Baixe `pySolex_Scan.py` (o ícone já vem embutido; `pySolex_Scan.ico` é opcional, para atalhos).
2. No SharpCap: **Scripting → Run Script…** e escolha o arquivo.
3. Clique no botão **pySolex-Scan** que aparece na barra do SharpCap.
   Para carregá-lo sempre: **File → SharpCap Settings → Startup Scripts**.

## Versão independente (stand-alone)

<img src="docs/standalone_window.png" width="600" alt="pySolex-Scan stand-alone">

**Requisitos:** Windows, Python 3.8+ (python.org), [ASCOM Platform](https://ascom-standards.org) e o driver ASCOM da
sua montagem (ex.: OnStep), e o pacote `pywin32` (`pip install pywin32`).

**Executar:** dê dois cliques em `run_standalone.bat` (ou `python pySolex_Scan_standalone.py`).
Para gerar um `.exe` que não precisa de Python, rode `build_exe.bat` (usa PyInstaller; o programa fica em `dist\pySolex-Scan.exe`).

**Como funciona:**
1. **Choose… / Connect**: escolha e conecte a montagem pelo seletor ASCOM.
2. Digite a **taxa de quadros real** da câmera (lida no seu programa de captura, com a ROI final), o pixel e o binning.
3. **1) Plan**: o programa escolhe a velocidade fixa da montagem e diz qual **limite de quadros** colocar no seu programa de captura.
4. **2) Scan**: um bipe e a mensagem **START recording** avisam para começar a gravar (com antecipação configurável);
   ao fim do disco a montagem para sozinha e aparece **STOP recording**.
5. **Sequence**: igual à versão do SharpCap (alternando, sempre a favor ou sempre contra), com pausa entre as passagens.
6. Se indicar a **pasta de captura**, o programa encontra o SER mais novo após cada varredura, grava os dados no
   cabeçalho e **confere a velocidade real**. Também é possível conferir qualquer SER pelo botão *Check a SER…*.

As configurações e o idioma ficam guardados em `%APPDATA%\pySolex_Scan_standalone.json`.
Se o driver ASCOM não aceitar a velocidade exata, o programa usa a mais próxima permitida e avisa no registro.

## Uso resumido (versão SharpCap)
1. Foco e alinhamento feitos (por exemplo com o [pySolex-Foccus](https://github.com/luishca-lab/pySolex-Foccus)); feche o outro script.
2. ROI no espectro, linha no centro, acompanhamento ligado.
3. Use as setas para deixar o Sol **fora da fenda**, do lado por onde vai entrar.
4. **1) Planejar** → **2) Varrer AR+** (ou AR−) → **PARAR** quando o Sol sair do outro lado.
5. Para várias passagens: escolha o modo da sequência, o número de varreduras e clique em **Iniciar**.
6. Processe os SER no JSol'Ex ou INTI.

**Confira o sentido na primeira vez:** desligue o acompanhamento por alguns segundos e veja para que lado o Sol anda;
com o acompanhamento ligado, a seta **AR+** deve movê-lo no mesmo sentido. Se a velocidade real medida diferir
da comandada em ≈ 1×, inverta a caixa **+1×**.

## Parâmetros padrão (editáveis na janela)
Focal do telescópio 500 mm, colimadora 80 mm, objetiva 125 mm, velocidades fixas 0,25 · 0,5 · 1 · 2 · 4 · 8 ×,
velocidade de retorno 8 ×, margem 15 % do diâmetro antes e depois do disco.

## Autoria
© 2026 **Prof. Dr. Luis Humberto C. Andrade** e **Sandro Marcio Lima** — Grupo de Espectroscopia Óptica e Fototérmica (GEOF),
Universidade Estadual de Mato Grosso do Sul (UEMS), Dourados-MS, Brasil.

Programa desenvolvido com o auxílio da inteligência artificial **Claude (Anthropic)**.

Licença MIT (ver `LICENSE`).

---
**English:** pySolex-Scan is a SharpCap (IronPython) script (plus a stand-alone Windows version that drives
the mount through ASCOM while any capture software records) that automates Sol'Ex spectroheliograph scans for mounts
with fixed speeds (e.g. OnStep). It measures the real frame rate, picks the best fixed mount speed, sets the
frame-rate limit, scans with or against the Sun's apparent motion (single scans or automatic sequences) and checks
the real scan speed from the recorded movie. Interface in English, Portuguese, French and Italian.
Developed by L. H. C. Andrade and S. M. Lima with the assistance of Claude (Anthropic). MIT License.

**Français :** pySolex-Scan est un script SharpCap (IronPython) qui automatise les balayages du spectrohéliographe
Sol'Ex pour les montures à vitesses fixes (p. ex. OnStep), dans le sens ou contre le mouvement apparent du Soleil,
avec vérification de la vitesse réelle. Interface en anglais, portugais, français et italien.

**Italiano:** pySolex-Scan è uno script per SharpCap (IronPython) che automatizza le scansioni dello spettroeliografo
Sol'Ex per montature a velocità fisse (es. OnStep), a favore o contro il moto apparente del Sole, con verifica della
velocità reale. Interfaccia in inglese, portoghese, francese e italiano.
## Como citar
Andrade, L. H. C.; Lima, S. M. *pySolex-Scan: automatic scan for the Sol'Ex spectroheliograph* (v1.2.1). Zenodo, 2026. https://doi.org/10.5281/zenodo.25459980
