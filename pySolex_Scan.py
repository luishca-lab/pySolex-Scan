# -*- coding: utf-8 -*-
"""
pySolex-Scan – automatic scan of the Sol'Ex spectroheliograph for SharpCap (IronPython)

Copyright (c) 2026 Prof. Dr. Luis Humberto C. Andrade and Sandro Marcio Lima
Grupo de Espectroscopia Óptica e Fototérmica (GEOF) – Universidade Estadual de Mato Grosso do Sul (UEMS),
Dourados-MS, Brazil.  MIT License (see LICENSE).

Developed by L. H. C. Andrade and S. M. Lima with the assistance of the artificial intelligence
Claude (Anthropic).

Installation: SharpCap > Scripting > Run Script... > choose this file.
A "pySolex-Scan" button appears on the SharpCap toolbar.

Features
  * Plan (Sun CENTERED on the slit): measures the real frame rate and, the first time, crosses
    the disc once in each direction without recording to MEASURE the real speed of the mount.
    No assumption is made about what the driver does with the tracking during MoveAxis.
    The scan step is chosen so that it does not exceed half the slit width (or 1 px).
  * Scan RA+ (WITH the Sun's apparent motion) / RA- (AGAINST): if the Sun is on the slit, the
    mount first leaves the disc without recording; then it records the whole disc and stops when
    the live brightness shows that the Sun has left the slit.
  * Sequence: N scans, alternating or always in the same direction.
  * Optional: center the Sun in the frame with Dec before Plan / Scan / Start. The two ends of the
    solar band are found in the live image and Dec is moved until the band is centered. The
    direction of the Dec axis is learned (if the band goes the wrong way, it is reversed).
  * Stop: stops mount and recording.
  * N/S/E/W arrows to center the Sun (configurable centering speed).
  * Interface in English, Português, Français or Italiano (selector at the bottom;
    the choice is remembered in pySolex_Scan_language.txt in the APPDATA folder).

Run one script at a time: align with pySolex-Foccus, close it, then open this one.
"""
VERSION = "1.5.0"
AUTHOR = "L. H. C. Andrade & S. M. Lima"

import os
import io
import re
import time
import math
import struct
import datetime

import clr
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
from System.Windows.Forms import (Form, Button, Label, TextBox, CheckBox, RichTextBox,
                                  NumericUpDown, Timer, GroupBox, FormStartPosition,
                                  RichTextBoxScrollBars, FormBorderStyle, ComboBox,
                                  ComboBoxStyle)
from System.Drawing import Rectangle, Point, Size, Color, Font, FontStyle, SystemColors, Bitmap, Icon

# ---------------------------------------------------------------------------
#  Default configuration (also editable in the window)
# ---------------------------------------------------------------------------
CFG = dict(
    observer="Luis Andrade",
    instrument="Sol'Ex 2400 l/mm, slit 7 um",
    telescope="Celestron 90 mm, f=500 mm",
    slit_um=7.0,            # slit width (um); also read from the Instrument text ("slit 7 um")
    f_tel=500.0,            # mm
    f_col=80.0,             # mm (Sol'Ex collimator)
    f_cam=125.0,            # mm (Sol'Ex camera lens)
    rates="0.25 0.5 1 2 4 8",   # fixed mount speeds (x sidereal), e.g. OnStep guide rates
    center_rate=8.0,        # speed of the centering arrows
    return_rate=8.0,        # speed used to go back between same-direction scans
    start_margin=0.02,      # automatic edges: sky left before the disc (fraction of diameter)
    start_rate=4.0,         # automatic edges: maximum speed used to leave the disc
    margin=0.08,            # fraction of the diameter before and after the disc
    dec_tol=0.015,          # Dec centering: tolerance (fraction of the frame width)
    test_s=3.0,             # duration of the frame-rate test
)

SIDEREAL = 15.041           # arcsec of RA per second of time (x cos dec)

# ---------------------------------------------------------------------------
#  Languages: English, Português, Français, Italiano
# ---------------------------------------------------------------------------
LANGS = [("en", "English"), ("pt", "Português"), ("fr", "Français"), ("it", "Italiano")]

STR = {
    # window / groups
    "title":        {"en": "Sol'Ex – Scan", "pt": "Sol'Ex – Varredura", "fr": "Sol'Ex – Balayage", "it": "Sol'Ex – Scansione"},
    "language":     {"en": "Language", "pt": "Idioma", "fr": "Langue", "it": "Lingua"},
    "g_center":     {"en": "Center (arrows)", "pt": "Centrar (setas)", "fr": "Centrer (flèches)", "it": "Centrare (frecce)"},
    "positioning":  {"en": "Step 1: leaving the disc, NOT recording (it moves the opposite way first).",
                     "pt": "Passo 1: saindo do disco, SEM gravar (é normal ir primeiro no sentido contrário).",
                     "fr": "Étape 1 : sortie du disque, SANS enregistrer (d'abord dans le sens inverse).",
                     "it": "Passo 1: uscita dal disco, SENZA registrare (prima nel senso opposto)."},
    "recentering":  {"en": "Going back to the center of the Sun...", "pt": "Voltando ao centro do Sol...",
                     "fr": "Retour au centre du Soleil...", "it": "Ritorno al centro del Sole..."},
    "back":         {"en": "Going back to the start side, NOT recording...", "pt": "Voltando ao lado inicial, SEM gravar...",
                     "fr": "Retour au côté de départ, SANS enregistrer...", "it": "Ritorno al lato iniziale, SENZA registrare..."},
    "cal_start":    {"en": "Measuring the real mount speed: crossing the Sun once each way (~1-2 min).",
                     "pt": "Medindo a velocidade real da montagem: atravesso o Sol uma vez em cada sentido (~1-2 min).",
                     "fr": "Mesure de la vitesse réelle : une traversée du Soleil dans chaque sens (~1-2 min).",
                     "it": "Misuro la velocità reale: un attraversamento del Sole per senso (~1-2 min)."},
    "cal_pass":     {"en": "Measured %s: command %g× → real %.2f×", "pt": "Medido %s: comando %g× → real %.2f×",
                     "fr": "Mesuré %s : commande %g× → réelle %.2f×", "it": "Misurato %s: comando %g× → reale %.2f×"},
    "cal_bad":      {"en": "Speed measurement failed. Center the Sun on the slit and plan again.",
                     "pt": "Não consegui medir a velocidade. Centre o Sol na fenda e planeje de novo.",
                     "fr": "Mesure de vitesse impossible. Centrez le Soleil sur la fente et replanifiez.",
                     "it": "Misura della velocità fallita. Centra il Sole sulla fenditura e ripianifica."},
    "choice":       {"en": "%s: command %g× → real speed %.2f×, disc in %.0f s", "pt": "%s: comando %g× → velocidade real %.2f×, disco em %.0f s",
                     "fr": "%s : commande %g× → vitesse réelle %.2f×, disque en %.0f s", "it": "%s: comando %g× → velocità reale %.2f×, disco in %.0f s"},
    "expo_tip":     {"en": "Low frame rate (%.0f fps). To scan at 4×: exposure below %.0f ms (raise the gain).",
                     "pt": "Taxa de quadros baixa (%.0f q/s). Para varrer a 4×: exposição abaixo de %.0f ms (aumente o ganho).",
                     "fr": "Cadence faible (%.0f i/s). Pour balayer à 4× : exposition sous %.0f ms (augmentez le gain).",
                     "it": "Frame rate basso (%.0f fps). Per scansionare a 4×: esposizione sotto %.0f ms (aumenta il guadagno)."},
    "step_info":    {"en": "Scan speed for a step of %.2f\": %.2f×", "pt": "Velocidade para passo de %.2f\": %.2f×",
                     "fr": "Vitesse pour un pas de %.2f\" : %.2f×", "it": "Velocità per un passo di %.2f\": %.2f×"},
    "real_live":    {"en": "Whole disc recorded. Real speed %.2f× (expected %.2f×)", "pt": "Disco inteiro gravado. Velocidade real %.2f× (prevista %.2f×)",
                     "fr": "Disque entier enregistré. Vitesse réelle %.2f× (prévue %.2f×)", "it": "Disco intero registrato. Velocità reale %.2f× (prevista %.2f×)"},
    "stall":        {"en": "The camera delivered no frames for %.1f s: this scan has a gap (disk or USB too slow).",
                     "pt": "A câmera ficou %.1f s sem entregar quadros: esta varredura tem uma falha (disco ou USB lento).",
                     "fr": "La caméra n'a livré aucune image pendant %.1f s : balayage avec un trou (disque ou USB trop lent).",
                     "it": "La camera non ha fornito frame per %.1f s: scansione con un vuoto (disco o USB lento)."},
    "learned":      {"en": "Speed noted: %s command %g× = real %.2f×.", "pt": "Velocidade anotada: %s comando %g× = real %.2f×.",
                     "fr": "Vitesse notée : %s commande %g× = réelle %.2f×.", "it": "Velocità annotata: %s comando %g× = reale %.2f×."},
    "chk_dec":      {"en": "Center in the frame (Dec) at start", "pt": "Centrar na imagem (Dec) no início",
                     "fr": "Centrer dans l'image (Dec) au début", "it": "Centra nell'immagine (Dec) all'inizio"},
    "dec_start":    {"en": "Centering the Sun in the frame with Dec...", "pt": "Centrando o Sol na imagem pelo Dec...",
                     "fr": "Centrage du Soleil dans l'image en Dec...", "it": "Centro il Sole nell'immagine con la Dec..."},
    "dec_off":      {"en": "Band %+.0f px from the center (%+.0f\")", "pt": "Faixa a %+.0f px do centro (%+.0f\")",
                     "fr": "Bande à %+.0f px du centre (%+.0f\")", "it": "Banda a %+.0f px dal centro (%+.0f\")"},
    "dec_ok":       {"en": "Sun centered in the frame (%+.0f px).", "pt": "Sol centrado na imagem (%+.0f px).",
                     "fr": "Soleil centré dans l'image (%+.0f px).", "it": "Sole centrato nell'immagine (%+.0f px)."},
    "dec_rev":      {"en": "The band went the wrong way: reversing Dec.", "pt": "A faixa foi para o lado errado: invertendo o Dec.",
                     "fr": "La bande est partie du mauvais côté : Dec inversée.", "it": "La banda è andata dal lato sbagliato: inverto la Dec."},
    "dec_skip":     {"en": "Sun outside the slit: Dec centering skipped.", "pt": "Sol fora da fenda: não centrei pelo Dec.",
                     "fr": "Soleil hors de la fente : centrage Dec ignoré.", "it": "Sole fuori dalla fenditura: centratura Dec saltata."},
    "dec_none":     {"en": "Ends of the solar band not found in the image: stopped. Put the Sun on the slit, or uncheck the Dec centering.",
                     "pt": "Não achei as pontas da faixa do Sol na imagem: parei. Coloque o Sol na fenda ou desmarque a centragem pelo Dec.",
                     "fr": "Extrémités de la bande introuvables : arrêt. Placez le Soleil sur la fente ou décochez le centrage Dec.",
                     "it": "Estremità della banda non trovate: fermato. Metti il Sole sulla fenditura o disattiva la centratura Dec."},
    "dec_fail":     {"en": "Dec did not center the band: stopped. Center it with the arrows, or uncheck the option.",
                     "pt": "O Dec não conseguiu centrar a faixa: parei. Centre pelas setas ou desmarque a opção.",
                     "fr": "La Dec n'a pas centré la bande : arrêt. Centrez avec les flèches ou décochez l'option.",
                     "it": "La Dec non ha centrato la banda: fermato. Centra con le frecce o disattiva l'opzione."},
    "no_edge":      {"en": "Edge of the Sun not found in %.0f s: stopped. Center the Sun and try again.",
                     "pt": "Borda do Sol não encontrada em %.0f s: parei. Centre o Sol e tente de novo.",
                     "fr": "Bord du Soleil introuvable en %.0f s : arrêt. Centrez le Soleil et réessayez.",
                     "it": "Bordo del Sole non trovato in %.0f s: fermato. Centra il Sole e riprova."},
    "no_live":      {"en": "No live brightness from the camera: stopped. Is the preview running?",
                     "pt": "Sem imagem ao vivo da câmera: parei. A pré-visualização está ligada?",
                     "fr": "Pas d'image en direct : arrêt. L'aperçu est-il actif ?",
                     "it": "Nessuna immagine dal vivo: fermato. L'anteprima è attiva?"},
    "stop":         {"en": "STOP", "pt": "PARAR", "fr": "STOP", "it": "STOP"},
    "speed":        {"en": "Speed ×", "pt": "Veloc. ×", "fr": "Vitesse ×", "it": "Veloc. ×"},
    "ra_note":      {"en": "RA+ = with the Sun's motion", "pt": "AR+ = a favor do movimento do Sol",
                     "fr": "AD+ = dans le sens du Soleil", "it": "AR+ = nel senso del moto del Sole"},
    "g_scan":       {"en": "Scan", "pt": "Varredura", "fr": "Balayage", "it": "Scansione"},
    "plan":         {"en": "1) Plan", "pt": "1) Planejar", "fr": "1) Planifier", "it": "1) Pianificare"},
    "scan_with":    {"en": "2) Scan RA+\n(with motion)", "pt": "2) Varrer AR+\n(a favor)",
                     "fr": "2) Balayer AD+\n(avec le mvt)", "it": "2) Scansione AR+\n(a favore)"},
    "scan_against": {"en": "2) Scan RA−\n(against)", "pt": "2) Varrer AR−\n(contra)",
                     "fr": "2) Balayer AD−\n(contre)", "it": "2) Scansione AR−\n(contro)"},
    "sequence":     {"en": "Sequence:", "pt": "Sequência:", "fr": "Séquence :", "it": "Sequenza:"},
    "start":        {"en": "Start", "pt": "Iniciar", "fr": "Démarrer", "it": "Avvia"},
    "mode0":        {"en": "Alternate (RA+ / RA−)", "pt": "Alternar (AR+ / AR−)",
                     "fr": "Alterner (AD+ / AD−)", "it": "Alternare (AR+ / AR−)"},
    "mode1":        {"en": "Always WITH apparent motion (RA+)", "pt": "Sempre A FAVOR do mov. aparente (AR+)",
                     "fr": "Toujours AVEC le mvt apparent (AD+)", "it": "Sempre A FAVORE del moto apparente (AR+)"},
    "mode2":        {"en": "Always AGAINST apparent motion (RA−)", "pt": "Sempre CONTRA o mov. aparente (AR−)",
                     "fr": "Toujours CONTRE le mvt apparent (AD−)", "it": "Sempre CONTRO il moto apparente (AR−)"},
    "g_equip":      {"en": "Equipment", "pt": "Equipamento", "fr": "Équipement", "it": "Attrezzatura"},
    "observer":     {"en": "Observer", "pt": "Observador", "fr": "Observateur", "it": "Osservatore"},
    "instrument":   {"en": "Instrument", "pt": "Instrumento", "fr": "Instrument", "it": "Strumento"},
    "telescope":    {"en": "Telescope", "pt": "Telescópio", "fr": "Télescope", "it": "Telescopio"},
    "f_tel":        {"en": "Tel. focal mm", "pt": "Focal tel. mm", "fr": "Focale tél. mm", "it": "Focale tel. mm"},
    "f_col":        {"en": "Collim. mm", "pt": "Colim. mm", "fr": "Collim. mm", "it": "Collim. mm"},
    "f_cam":        {"en": "Camera mm", "pt": "Câmera mm", "fr": "Caméra mm", "it": "Camera mm"},
    "rates":        {"en": "Fixed mount speeds (×):", "pt": "Velocidades fixas (×):",
                     "fr": "Vitesses fixes (×) :", "it": "Velocità fisse (×):"},
    "ret":          {"en": "Return ×", "pt": "Retorno ×", "fr": "Retour ×", "it": "Ritorno ×"},
    "margin":       {"en": "Margin outside disc (%)", "pt": "Margem fora do disco (%)",
                     "fr": "Marge hors disque (%)", "it": "Margine fuori disco (%)"},
    "rename":       {"en": "Rename SER with UTC date/time", "pt": "Renomear SER com data/hora UTC",
                     "fr": "Renommer le SER avec date/heure UTC", "it": "Rinomina SER con data/ora UTC"},
    "close":        {"en": "Close", "pt": "Fechar", "fr": "Fermer", "it": "Chiudi"},
    "log":          {"en": "Log", "pt": "Registro", "fr": "Journal", "it": "Registro"},
    "RA+":          {"en": "RA+", "pt": "AR+", "fr": "AD+", "it": "AR+"},
    "RA-":          {"en": "RA−", "pt": "AR−", "fr": "AD−", "it": "AR−"},
    # log messages
    "ready":        {"en": "pySolex-Scan v%s ready.", "pt": "pySolex-Scan v%s pronto.",
                     "fr": "pySolex-Scan v%s prêt.", "it": "pySolex-Scan v%s pronto."},
    "no_mount":     {"en": "Mount not connected in SharpCap (arrows and scanning will not work).",
                     "pt": "Montagem não conectada no SharpCap (setas e varredura não vão funcionar).",
                     "fr": "Monture non connectée dans SharpCap (flèches et balayage inactifs).",
                     "it": "Montatura non collegata in SharpCap (frecce e scansione non funzioneranno)."},
    "mount_info":   {"en": "Mount: %s  | tracking: %s", "pt": "Montagem: %s  | acompanhamento: %s",
                     "fr": "Monture : %s  | suivi : %s", "it": "Montatura: %s  | inseguimento: %s"},
    "mount_ok":     {"en": "Mount connected.", "pt": "Montagem conectada.", "fr": "Monture connectée.",
                     "it": "Montatura collegata."},
    "mount_nc":     {"en": "Mount not connected.", "pt": "Montagem não conectada.", "fr": "Monture non connectée.",
                     "it": "Montatura non collegata."},
    "rec_running":  {"en": "A recording is running; stop it first.", "pt": "Há uma gravação em andamento; pare-a antes.",
                     "fr": "Un enregistrement est en cours ; arrêtez-le d'abord.",
                     "it": "C'è una registrazione in corso; fermarla prima."},
    "moving":       {"en": "Moving %s at %g× (click STOP to stop)", "pt": "Movendo %s a %g× (clique PARAR para parar)",
                     "fr": "Déplacement %s à %g× (cliquez STOP pour arrêter)",
                     "it": "Movimento %s a %g× (premere STOP per fermare)"},
    "fps_test":     {"en": "Frame-rate test (%g s) with the current ROI...", "pt": "Teste de taxa de quadros (%g s) com a ROI atual...",
                     "fr": "Test de cadence (%g s) avec la ROI actuelle...", "it": "Test del frame rate (%g s) con la ROI attuale..."},
    "fps_read_err": {"en": "Could not read the frame rate: ", "pt": "Não consegui ler a taxa de quadros: ",
                     "fr": "Impossible de lire la cadence : ", "it": "Impossibile leggere il frame rate: "},
    "fps_missing":  {"en": "Frame rate not found in the camera settings file.",
                     "pt": "Taxa de quadros não encontrada no arquivo de configurações da câmera.",
                     "fr": "Cadence introuvable dans le fichier de réglages de la caméra.",
                     "it": "Frame rate non trovato nel file di impostazioni della camera."},
    "bad_rates":    {"en": "Invalid speed list.", "pt": "Lista de velocidades inválida.",
                     "fr": "Liste de vitesses invalide.", "it": "Elenco di velocità non valido."},
    "plan_info":    {"en": "Real rate: %.1f fps | scale %.3f\"/px | Sun %.0f\" (%.0f px), dec %.1f°",
                     "pt": "Taxa real: %.1f q/s | escala %.3f\"/px | Sol %.0f\" (%.0f px), dec %.1f°",
                     "fr": "Cadence réelle : %.1f i/s | échelle %.3f\"/px | Soleil %.0f\" (%.0f px), déc %.1f°",
                     "it": "Frame rate reale: %.1f fps | scala %.3f\"/px | Sole %.0f\" (%.0f px), dec %.1f°"},
    "no_limit":     {"en": "No frame-rate limit ≥ target; leave it at 'Maximum'.",
                     "pt": "Sem limite de quadros ≥ alvo; deixe em 'Maximum'.",
                     "fr": "Aucune limite de cadence ≥ cible ; laissez sur 'Maximum'.",
                     "it": "Nessun limite di frame rate ≥ obiettivo; lasciare su 'Maximum'."},
    "limit_set":    {"en": "SharpCap frame-rate limit: %s", "pt": "Limite de quadros do SharpCap: %s",
                     "fr": "Limite de cadence SharpCap : %s", "it": "Limite frame rate di SharpCap: %s"},
    "limit_manual": {"en": "Set the frame-rate limit by hand to ~%.0f fps (%s)",
                     "pt": "Ajuste o limite de quadros à mão para ~%.0f q/s (%s)",
                     "fr": "Réglez la limite de cadence à la main à ~%.0f i/s (%s)",
                     "it": "Imposta a mano il limite di frame rate a ~%.0f fps (%s)"},
    "bad_speed":    {"en": "Invalid speed.", "pt": "Velocidade inválida.", "fr": "Vitesse invalide.", "it": "Velocità non valida."},
    "with":         {"en": "with the apparent motion", "pt": "a favor do movimento aparente",
                     "fr": "dans le sens du mouvement apparent", "it": "a favore del moto apparente"},
    "against":      {"en": "against the apparent motion", "pt": "contra o movimento aparente",
                     "fr": "contre le mouvement apparent", "it": "contro il moto apparente"},
    "seq_stopped":  {"en": "Sequence interrupted.", "pt": "Sequência interrompida.", "fr": "Séquence interrompue.",
                     "it": "Sequenza interrotta."},
    "rec_end":      {"en": "Recording finished (%.1f s): %s", "pt": "Gravação encerrada (%.1f s): %s",
                     "fr": "Enregistrement terminé (%.1f s) : %s", "it": "Registrazione terminata (%.1f s): %s"},
    "ser_hdr":      {"en": "SER header not updated: ", "pt": "Cabeçalho SER não atualizado: ",
                     "fr": "En-tête SER non mis à jour : ", "it": "Intestazione SER non aggiornata: "},
    "renamed":      {"en": "Renamed: ", "pt": "Renomeado: ", "fr": "Renommé : ", "it": "Rinominato: "},
    "not_renamed":  {"en": "Not renamed: ", "pt": "Não renomeei: ", "fr": "Non renommé : ", "it": "Non rinominato: "},
    "plan_first":   {"en": "Plan first (button 1).", "pt": "Faça primeiro o planejamento (botão 1).",
                     "fr": "Planifiez d'abord (bouton 1).", "it": "Pianifica prima (pulsante 1)."},
    "seq_start":    {"en": "Sequence of %d scans – %s.", "pt": "Sequência de %d varreduras – %s.",
                     "fr": "Séquence de %d balayages – %s.", "it": "Sequenza di %d scansioni – %s."},
    "seq_item":     {"en": "Scan %d/%d (%s): %.0f s", "pt": "Varredura %d/%d (%s): %.0f s",
                     "fr": "Balayage %d/%d (%s) : %.0f s", "it": "Scansione %d/%d (%s): %.0f s"},
    "seq_done":     {"en": "Sequence completed.", "pt": "Sequência concluída.", "fr": "Séquence terminée.",
                     "it": "Sequenza completata."},
    "lang_set":     {"en": "Language: English", "pt": "Idioma: Português", "fr": "Langue : Français",
                     "it": "Lingua: Italiano"},
    "credit":       {"en": "developed with the assistance of Claude, Anthropic",
                     "pt": "desenvolvido com auxílio de Claude, Anthropic",
                     "fr": "développé avec l'aide de Claude, Anthropic",
                     "it": "sviluppato con l'aiuto di Claude, Anthropic"},
}

_LANG = ["en"]


def T(key):
    d = STR.get(key)
    if d is None:
        return key
    return d.get(_LANG[0]) or d["en"]


def _lang_file():
    base = os.environ.get("APPDATA") or os.environ.get("USERPROFILE") or os.path.expanduser("~")
    return os.path.join(base, "pySolex_Scan_language.txt")


def load_language():
    try:
        with open(_lang_file(), "r") as f:
            code = f.read().strip()
        if code in [c for c, n in LANGS]:
            _LANG[0] = code
    except Exception:
        pass
    return _LANG[0]


def save_language(code):
    _LANG[0] = code
    try:
        with open(_lang_file(), "w") as f:
            f.write(code)
    except Exception:
        pass


# ===========================================================================
#  Calculations (pure Python – testable outside SharpCap)
# ===========================================================================
def julian_day_utc(t=None):
    """UTC Julian day from the system clock (Unix epoch = JD 2440587.5)."""
    if t is None:
        t = time.time()
    return 2440587.5 + t / 86400.0


def solar_ephemeris(jd):
    """Low-precision solar ephemeris (Meeus, ch. 25 and 29).
    Returns dict: diam (arcsec), dec (rad), P (deg), B0 (deg)."""
    T = (jd - 2451545.0) / 36525.0
    L0 = 280.46646 + T * (36000.76983 + 0.0003032 * T)
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)
    Mr = math.radians(M)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    C = ((1.914602 - T * (0.004817 + 0.000014 * T)) * math.sin(Mr)
         + (0.019993 - 0.000101 * T) * math.sin(2 * Mr)
         + 0.000289 * math.sin(3 * Mr))
    true_long = L0 + C
    nu = math.radians(M + C)
    R = 1.000001018 * (1 - e * e) / (1 + e * math.cos(nu))           # AU
    omega = math.radians(125.04 - 1934.136 * T)
    lam = math.radians(true_long - 0.00569 - 0.00478 * math.sin(omega))
    eps0 = 23.0 + (26.0 + (21.448 - T * (46.815 + T * (0.00059 - 0.001813 * T))) / 60.0) / 60.0
    eps = math.radians(eps0 + 0.00256 * math.cos(omega))
    dec = math.asin(math.sin(eps) * math.sin(lam))
    # position angle P and heliographic latitude B0 of the disc centre
    I = math.radians(7.25)
    K = math.radians(73.6667 + 1.3958333 * (jd - 2396758.0) / 36525.0)
    lam_c = lam + math.radians(0.00569)   # longitude without aberration/nutation (approx.)
    x = math.atan(-math.cos(lam) * math.tan(eps))
    y = math.atan(-math.cos(lam_c - K) * math.tan(I))
    P = math.degrees(x + y)
    B0 = math.degrees(math.asin(math.sin(lam_c - K) * math.sin(I)))
    return dict(diam=2.0 * 959.63 / R, dec=dec, P=P, B0=B0, R=R)


def image_scale(pix_um, f_tel, f_col, f_cam):
    """Scale on the camera (arcsec/px): the telescope image is magnified f_cam/f_col."""
    return 206265.0 * pix_um * 1e-3 / (f_tel * f_cam / f_col)


def plan_scan(fps, scale, dec, diam, rates):
    """Ideal speed (1 px/frame) and the highest fixed speed that does not exceed it."""
    cosd = math.cos(dec)
    v_ideal = scale * fps / (SIDEREAL * cosd)
    ok = [v for v in rates if v <= v_ideal * 1.0001]
    if not ok:
        return dict(v_ideal=v_ideal, rate=None)
    v = max(ok)
    return dict(v_ideal=v_ideal, rate=v,
                fps_target=v * SIDEREAL * cosd / scale,
                t_disc=diam / (SIDEREAL * v * cosd),
                n_px=diam / scale)


def parse_rates(text):
    out = []
    for tok in re.split(r"[\s;]+", text.strip()):
        if tok:
            out.append(float(tok.replace(",", ".")))
    return sorted(out)


def to_float(text, default=0.0):
    try:
        return float(str(text).strip().replace(",", "."))
    except Exception:
        return default


def seq_direction(mode, k):
    """Direction of scan number k (0-based) for sequence mode 0/1/2."""
    if mode == 1:
        return "RA+"
    if mode == 2:
        return "RA-"
    return "RA+" if k % 2 == 0 else "RA-"


def scan_step(scale, slit_um, f_tel):
    """Largest useful scan step (arcsec): half the slit width on the sky, but at least 1 px."""
    return max(scale, 0.5 * 206265.0 * slit_um * 1e-3 / f_tel)


def solve_mount(v_plus, v_minus, cmd):
    """From the real speeds measured for the same command in the two directions returns
    (gain, offset, swap). real(RA-) = gain*c + offset ; real(RA+) = gain*c - offset.
    When the driver stops the tracking during MoveAxis, the pass AGAINST the apparent motion is
    the faster one (offset = +1). A negative offset means that the axis is reversed (swap)."""
    gain = 0.5 * (v_plus + v_minus) / cmd
    off = 0.5 * (v_minus - v_plus)
    if abs(gain - 1) < 0.08:
        gain = 1.0
    for k in (-1.0, 0.0, 1.0):
        if abs(off - k) < 0.35:
            off = k
    swap = off < -0.5
    return gain, abs(off) if swap else off, swap


def choose_rate(rates, target, gain, offset, direction, measured=None):
    """Fixed command whose REAL speed is the highest one not above target (+10 %); if there is
    none, the slowest one that really moves. Returns (command, real speed) or None."""
    sg = 1.0 if direction == "RA-" else -1.0
    measured = measured or {}          # {(direction, command): real speed} from previous scans
    opts = [(measured.get((direction, c), gain * c + sg * offset), c) for c in rates]
    opts = [o for o in opts if o[0] >= 0.3]
    if not opts:
        return None
    good = [o for o in opts if o[0] <= 1.1 * target]
    r, c = max(good) if good else min(opts)
    return c, r


def band_offset(prof, width, disc_px):
    """Offset (px, + = right) between the center of the solar band and the center of the frame.
    prof = mean brightness of equal vertical strips. If one end of the band is outside the
    frame, the other end and the solar diameter are used. None = no end found."""
    n = len(prof)
    if n < 8:
        return None
    srt = sorted(prof)
    lo, hi = srt[0], srt[int(0.9 * (n - 1))]
    if hi <= 0 or hi < 1.3 * lo:
        return None
    lev = lo + 0.4 * (hi - lo)
    inside = [i for i in range(n) if prof[i] > lev]
    a, b = inside[0], inside[-1]
    if b - a < 2:
        return None
    w = width / float(n)
    left = right = None
    if a > 0:           # linear interpolation between the centers of the strips
        left = (a - 0.5 + (lev - prof[a - 1]) / float(prof[a] - prof[a - 1])) * w
    if b < n - 1:
        right = (b + 0.5 + (prof[b] - lev) / float(prof[b] - prof[b + 1])) * w
    if left is None and right is None:
        return None
    if left is None:
        c = min(right - 0.5 * disc_px, 0.5 * right)
    elif right is None:
        c = max(left + 0.5 * disc_px, 0.5 * (left + width))
    else:
        c = 0.5 * (left + right)
    return c - 0.5 * width


class EdgeWatch(object):
    """Follows the live mean brightness and tells when the disc has left the slit.
    levels are (time, brightness); lo/hi may come from a previous pass."""

    def __init__(self, t0, window, lo=None, hi=None):
        self.t0 = t0
        self.window = window      # s; time to cross ~3 % of the disc
        self.lo = lo
        self.hi = hi
        self.data = []
        self.t_out = None         # disc has left the slit (confirmed by the plateau)
        self.t_mid = None         # last moment above half brightness (0.067 D before the limb)
        self.seen_disc = False    # set to True by the caller when starting on the disc
        self.t_in = None          # disc has entered the slit (needs known lo/hi)

    def add(self, t, v):
        self.lo = v if self.lo is None else min(self.lo, v)
        self.hi = v if self.hi is None else max(self.hi, v)
        self.data.append((t, v))
        while self.data and self.data[0][0] < t - 1.5 * self.window:
            self.data.pop(0)
        mid = 0.5 * (self.lo + self.hi)
        contrast = self.hi > 1.2 * self.lo and self.hi > 0
        if v > mid and contrast and self.t_in is None:
            self.t_in = t
        if self.t_out is None and contrast and v < mid and self.seen_disc:
            recent = [b for (a, b) in self.data if a >= t - self.window]
            if (self.data[0][0] <= t - self.window and len(recent) >= 3
                    and max(recent) - min(recent) < 0.04 * (self.hi - self.lo)):
                self.t_out = t
        if v > mid and contrast:
            self.seen_disc = True
        if v > mid or self.t_mid is None:
            self.t_mid = t


def return_time(scan_seconds, v_scan, v_return):
    """Time needed to go back over the same sky distance at the return speed."""
    if v_return <= 0:
        return 0.0
    return scan_seconds * v_scan / float(v_return)


# ---------------------------------------------------------------------------
#  SER: sample reading and header writing
#  SER v3 header: 178 bytes; Observer @42, Instrument @82, Telescope @122 (40 bytes each)
# ---------------------------------------------------------------------------
SER_HEADER = 178


def ser_info(path):
    with open(path, "rb") as f:
        h = f.read(SER_HEADER)
    color, little, w, hgt, depth, nfr = struct.unpack("<6i", h[18:42])
    bpp = 1 if depth <= 8 else 2
    planes = 3 if color in (100, 101) else 1
    return dict(w=w, h=hgt, depth=depth, n=nfr, bpp=bpp, planes=planes,
                frame_bytes=w * hgt * bpp * planes)


def ser_write_text(path, observer, instrument, telescope):
    def fix(s):
        b = s.encode("ascii", "replace")[:40]
        return b + b" " * (40 - len(b))
    with open(path, "r+b") as f:
        f.seek(42)
        f.write(fix(observer) + fix(instrument) + fix(telescope))


def ser_brightness_curve(path, n_rows=5, step=8):
    """Mean brightness of each frame, sampled on n_rows rows (1 pixel every `step`)
    in the central half of the width. Returns (brightness_list, timestamps_or_None)."""
    inf = ser_info(path)
    size = os.path.getsize(path)
    fb = inf["frame_bytes"]
    n = inf["n"]
    n_avail = (size - SER_HEADER) // fb
    if n <= 0 or n > n_avail:
        n = n_avail
    w, h, bpp, pl = inf["w"], inf["h"], inf["bpp"], inf["planes"]
    x0, x1 = w // 4, (3 * w) // 4
    rows = [int(h * (k + 1) / float(n_rows + 1)) for k in range(n_rows)]
    pix = bpp * pl
    curve = []
    with open(path, "rb") as f:
        for i in range(n):
            base = SER_HEADER + i * fb
            acc = 0
            cnt = 0
            for r in rows:
                f.seek(base + (r * w + x0) * pix)
                raw = f.read((x1 - x0) * pix)
                if bpp == 1:
                    vals = bytearray(raw[0::step * pix])
                else:
                    m = len(raw) // 2
                    words = struct.unpack("<%dH" % m, raw[:2 * m])
                    vals = words[0::step * pl]
                acc += sum(vals)
                cnt += len(vals)
            curve.append(acc / float(max(1, cnt)))
        stamps = None
        tail = SER_HEADER + n * fb
        if size >= tail + 8 * n:
            f.seek(tail)
            stamps = struct.unpack("<%dq" % n, f.read(8 * n))
            if stamps[-1] <= stamps[0]:
                stamps = None
    return curve, stamps


def disc_transit(curve, stamps=None, smooth=3):
    """Finds the frames where the disc enters and leaves the slit (half height between sky and disc)."""
    n = len(curve)
    sm = []
    for i in range(n):
        a, b = max(0, i - smooth), min(n, i + smooth + 1)
        sm.append(sum(curve[a:b]) / float(b - a))
    s = sorted(sm)
    sky = s[int(0.05 * (n - 1))]
    disc = s[int(0.95 * (n - 1))]
    if disc < 1.5 * sky or disc <= 0:
        raise ValueError("low disc/sky contrast")
    half = 0.5 * (sky + disc)
    inside = [i for i in range(n) if sm[i] > half]
    i_in, i_out = inside[0], inside[-1]
    dt = None
    if stamps:
        dt = (stamps[i_out] - stamps[i_in]) * 1e-7      # SER: 100 ns units
    return dict(n=n, i_in=i_in, i_out=i_out, frames=i_out - i_in,
                complete=(i_in > 2 and i_out < n - 3), t_cross=dt)


def check_speed(transit, wall_seconds, v_cmd, diam, dec, scale):
    """Compares the real speed (from the disc transit) with the commanded one."""
    cosd = math.cos(dec)
    t = transit["t_cross"]
    if t is None:   # no timestamps: estimate from wall-clock time
        t = transit["frames"] * wall_seconds / float(max(1, transit["n"]))
    out = dict(t_cross=t)
    if t > 0:
        out["v_real"] = diam / (SIDEREAL * cosd * t)
        out["px_per_frame"] = (diam / scale) / float(max(1, transit["frames"]))
        if v_cmd > 0:
            out["t_expected"] = diam / (SIDEREAL * cosd * v_cmd)
            out["factor"] = out["v_real"] / v_cmd
    return out


def read_actual_fps(settings_path):
    """Reads 'ActualFrameRate' from SharpCap's .CameraSettings.txt file."""
    with io.open(settings_path, "r", encoding="utf-8", errors="replace") as fp:
        for line in fp:
            if "ActualFrameRate" in line and "=" in line:
                m = re.search(r"[-+]?\d+(?:[.,]\d+)?", line.split("=", 1)[1])
                if m:
                    return float(m.group(0).replace(",", "."))
    return None


# ===========================================================================
#  User interface (runs only inside SharpCap)
# ===========================================================================
def _sc():
    return SharpCap            # noqa: F821  (SharpCap global object)


# Program icon (PNG embedded in base64: the script stays a single file)
ICON24_PNG = "iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAYAAADgdz34AAAFnElEQVR4XnWWbYhcVxnHf889587bzu5O9jWpJtvE7AYjzRIWxELVooJvtNovtQgWQUk/9pOBIkWl/VAwoAgWX7Ao9ZMo2FQ/aCj9UA2CxrixxkiqwWTTZLPd2d3Z2Zl773mTc2cnsdo8zDD3Xs78n/M8///zP1cYRAL4pRMn0iuvXjjevvzHVnViP40904Jzu0vuHoIEtALnNtsTnOfcOTPElOHF5HuWPmsL+4zp945+/OTXku5ba/z+heepj7fwwyQSl4fyc5fwInLRefv01r+Xfxmx4z+YPHj8IR/ktNIpn/rqN5g+dDj84uSTtK9dQaUVQgiUC98h3pYrBJFEEb8e9/DmlfMvy9zch2sd6SybLJt/7Ns/cu/7xP360ivnUKmiOjKK876ELROEMAAsK7kTw7tEJfzq2afsjYt/U2mtenkstBd1224sap0siEg4+5Pv6enDB0k0vPrdUyAJ1QRGK5BlO7z/Qw9iOm3euPg6ulonN4HMBnpOsEHKRJsrV7XSKgTvF9pufFGLsMeHgKqk/OsPr/HC44/y6LeeZ9977+PcD06xd3YPpHBvvsaxhRaXVm4y+uffIc1xDIrCJuxk0C6E3AlprUaSJGWlEVuDCwRF8J762DjdtZu8eOJx9k63OHBglv0jwmOtPh8cEyoLKTe6NfbPNkh0hSL3bIrmxliVeg/WMiGLcGHIjAt60MnBA28tulan4nNk4zoHxhQnZ7ZZOlpFzY6SHW6S/nOT2kwKaKRrmNrO0M7iqzWMhTWbEIU95EXHu6Ci9AZJxDtGazDW0HxxosuxeU33ngaT727iRidJ6hskzSZaoloCuQjjW4ZZCnrVCl3j2bYDPiL2oIIIvquQajKYmWMVw/33BK4mCm2a3HpzBD3VRI2MQLVZVq2dwxtPKBStrmFMabaUsGPujIoGSwjqdoJUAmkiLNYNjZZi6r4xqvNzsO8AO5OHcGffQNIUfAClUKlD0kAlcTSxVJQmUmx9guB2Kyg5GLQokUBFAjMVT1LVpbZt36G2t3GVbQh+8B3OgwzGQkSo+IBOQuk7cWJim97WomG7SjpCwFtwuaFmutAXkt4mGAOmAFHgPcFH1QyF8l8Kig8FtLWQ7JIc1zkfyL2wWgim69Adg0vXeesfq9SWjpH4glBkoFKCsXgTCC7EXOQI1gVctLiYYECyjTK6raLCgbGBv+xoPrNVcONSj7ySs2/WUPPbuDyHvE/QAZt7bBHwhcd46CLkNsTJKsPiynaV/Rq4TNx9wBjPcqY4uwqTPctcK2W2Cnarj88Ntldgdhy257GZJ+SBDVFsGUoFuVKRgyz/x0Gkb7uAmg78uF1lJs04In1WKz38pMH0HHnHoSoel3tC39I2jptpk07m6Fni6XA7ktioAVFDFQlZELYK4WqW8NytOr9dEXrXCsK6wfcDruvxOx7T96yndW7N3Mv1m5tsFFK2J2JFzIitIciQcZP1S7uI7K8FyFLoVeHUluJgkfPpIzmd7g4r69tIU9gwlk4qfPS5H6J/8xJnvvNNqs1RlNaDDUsQHZxsiERJWqYPzdOcmsJbX4o77qFW2rVwPetyYe8iRX2dTqbQtUapD+lm/OnnP+VjJ7/O6LvmOHPqmXKjEh01YjM3V2t01XLR35n/5FPPuiMPfkTn3axccMcGY1GxUF+OTxyqYdUiCdurbzK7cJTZhRm+/7nP28uvvaKqzeblXsMtlp5Ub+1/SBJ1ujx7Bzb4jqfu0CFLr9+dZFvkPPDlJ3ngS0/w0tNfkb+f+TWVxgjemof7m9dejttM4kVw9hES+Wt07eHw/+9vIDZzYAyxDGetNPZMydzSB+TFJ74gF07/zOt6/XVjikci5u1Df/hmAUtpfaJ93BNa5RiGcLezfjfieWXJOytlxRMHFzfbV5bPA7dfW/4DOuHoFQMsYxcAAAAASUVORK5CYII="
ICON32_PNG = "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"


def _icon_bitmap(b64, name):
    """Writes the embedded PNG to the TEMP folder and loads it with Image.FromFile
    (same method SharpCap's own examples use; a Bitmap built from a stream that is later
    released may not be drawn on the toolbar)."""
    from System import Convert
    from System.IO import Path, File
    from System.Drawing import Image
    path = Path.Combine(Path.GetTempPath(), name)
    try:
        File.WriteAllBytes(path, Convert.FromBase64String(b64))
    except Exception:
        pass   # file may be locked by a previous run: reuse it
    return Image.FromFile(path)


class ScanWindow(Form):
    def __init__(self):
        Form.__init__(self)
        load_language()
        try:
            self.Icon = Icon.FromHandle(Bitmap(_icon_bitmap(ICON32_PNG, "pySolex_Scan_32.png")).GetHicon())
        except Exception:
            pass
        self.FormBorderStyle = FormBorderStyle.FixedDialog
        self.MaximizeBox = False
        self.ClientSize = Size(880, 526)
        self.StartPosition = FormStartPosition.CenterScreen
        self.TopMost = True

        self.plan = None          # planning result
        self.scan_dir = None      # "RA+" or "RA-"
        self.t_start = None
        self.saved_tracking = True
        self.test_created_settings = False
        self.fps = None           # measured frame rate
        self.cal = None           # (gain, offset) of the mount, measured by Plan
        self.sgn = {"RA+": -1.0, "RA-": 1.0}   # sign of MoveAxis for each direction
        self.cal_v = {}
        self.measured = {}        # {(direction, command): real speed} learned from the scans
        self.queue = []           # passes to do: (phase, direction)
        self.phase = None         # pos / cal / scan / back / center / wait
        self.watch = None
        self.watch_cam = None
        self.samples = []         # filled by the camera thread
        self.last = None          # last (time, brightness)
        self.t_sample = 0.0
        self.levels = (None, None)
        self.want_prof = False    # Dec centering: the camera thread also measures the profile
        self.prof = None          # (time, strips, frame width)
        self.prof_err = None
        self.dec_sgn = 1.0        # learned: sign of MoveAxis(1) that moves the band to the left
        self._tx = []             # (control, key) pairs translated on language change

        self._build()
        self._apply_texts()
        self.timer = Timer()
        self.timer.Tick += self._on_tick
        self.timer_mode = None
        self.FormClosing += self._on_close
        self.log(T("ready") % VERSION)
        self._report_mount()

    # ---------------- window construction ----------------
    def _reg(self, ctl, key):
        if key:
            self._tx.append((ctl, key))
        return ctl

    def _lbl(self, parent, key, x, y, w=None):
        l = Label()
        l.Location = Point(x, y + 3)
        if w:
            l.Width = w
        else:
            l.AutoSize = True
        parent.Controls.Add(l)
        return self._reg(l, key)

    def _txt(self, parent, text, x, y, w):
        t = TextBox()
        t.Text = text
        t.Location = Point(x, y)
        t.Width = w
        parent.Controls.Add(t)
        return t

    def _btn(self, parent, key, x, y, w, h, handler, bold=False):
        b = Button()
        b.Location = Point(x, y)
        b.Size = Size(w, h)
        if bold:
            b.Font = Font(b.Font, FontStyle.Bold)
        b.Click += handler
        parent.Controls.Add(b)
        return self._reg(b, key)

    def _group(self, key, x, y, w, h):
        g = GroupBox()
        g.Location = Point(x, y)
        g.Size = Size(w, h)
        self.Controls.Add(g)
        return self._reg(g, key)

    def _build(self):
        # --- group: mount (centering) ---
        g1 = self._group("g_center", 10, 8, 250, 226)
        cx, cy, s = 95, 22, 46
        self._btn(g1, None, cx, cy, s, 38, lambda a, b: self.nudge(1, +1), True).Text = "DEC+"
        self._btn(g1, "RA+", cx - s - 6, cy + 44, s, 38, lambda a, b: self.nudge(0, -1), True)
        self.btn_halt = self._btn(g1, "stop", cx, cy + 44, s, 38, self.on_stop, True)
        self.btn_halt.BackColor = Color.LightCoral
        self._btn(g1, "RA-", cx + s + 6, cy + 44, s, 38, lambda a, b: self.nudge(0, +1), True)
        self._btn(g1, None, cx, cy + 88, s, 38, lambda a, b: self.nudge(1, -1), True).Text = "DEC−"
        self._lbl(g1, "speed", 8, 140)
        self.t_center = self._txt(g1, "%g" % CFG["center_rate"], 80, 138, 40)
        self._lbl(g1, "ra_note", 8, 168, 235)

        # --- group: scan ---
        g2 = self._group("g_scan", 270, 8, 250, 226)
        self.btn_plan = self._btn(g2, "plan", 10, 20, 110, 32, self.on_plan, True)
        self._lbl(g2, "speed", 128, 26)
        self.t_rate = self._txt(g2, "1", 200, 23, 40)
        self._btn(g2, "scan_with", 10, 78, 110, 40, lambda a, b: self.on_single("RA+"), True)
        self._btn(g2, "scan_against", 130, 78, 110, 40, lambda a, b: self.on_single("RA-"), True)
        self._lbl(g2, "sequence", 10, 126)
        self.n_seq = NumericUpDown()
        self.n_seq.Minimum = 1
        self.n_seq.Maximum = 99
        self.n_seq.Value = 10
        self.n_seq.Location = Point(85, 124)
        self.n_seq.Width = 45
        g2.Controls.Add(self.n_seq)
        self.btn_seq = self._btn(g2, "start", 138, 121, 102, 28, self.on_sequence)
        self.cmb_mode = ComboBox()
        self.cmb_mode.DropDownStyle = ComboBoxStyle.DropDownList
        self.cmb_mode.Location = Point(10, 158)
        self.cmb_mode.Width = 230
        g2.Controls.Add(self.cmb_mode)
        self.chk_dec = CheckBox()
        self.chk_dec.Location = Point(10, 192)
        self.chk_dec.AutoSize = True
        g2.Controls.Add(self.chk_dec)
        self._reg(self.chk_dec, "chk_dec")

        # --- group: equipment / optics ---
        g3 = self._group("g_equip", 10, 241, 510, 230)
        y = 22
        self._lbl(g3, "observer", 10, y, 90)
        self.t_obs = self._txt(g3, CFG["observer"], 105, y, 390)
        y += 28
        self._lbl(g3, "instrument", 10, y, 90)
        self.t_ins = self._txt(g3, CFG["instrument"], 105, y, 390)
        y += 28
        self._lbl(g3, "telescope", 10, y, 90)
        self.t_tel = self._txt(g3, CFG["telescope"], 105, y, 390)
        y += 32
        self._lbl(g3, "f_tel", 10, y, 92)
        self.t_ftel = self._txt(g3, "%g" % CFG["f_tel"], 105, y, 55)
        self._lbl(g3, "f_col", 170, y, 70)
        self.t_fcol = self._txt(g3, "%g" % CFG["f_col"], 242, y, 45)
        self._lbl(g3, "f_cam", 296, y, 74)
        self.t_fcam = self._txt(g3, "%g" % CFG["f_cam"], 372, y, 45)
        y += 30
        self._lbl(g3, "rates", 10, y, 150)
        self.t_rates = self._txt(g3, CFG["rates"], 165, y, 150)
        self._lbl(g3, "ret", 325, y, 65)
        self.t_ret = self._txt(g3, "%g" % CFG["return_rate"], 392, y, 40)
        y += 30
        self._lbl(g3, "margin", 10, y, 150)
        self.t_marg = self._txt(g3, "%g" % (100 * CFG["margin"]), 165, y, 40)
        self.chk_rename = CheckBox()
        self.chk_rename.Location = Point(225, y + 2)
        self.chk_rename.AutoSize = True
        g3.Controls.Add(self.chk_rename)
        self._reg(self.chk_rename, "rename")

        # --- language + close ---
        self._lbl(self, "language", 10, 487)
        self.cmb_lang = ComboBox()
        self.cmb_lang.DropDownStyle = ComboBoxStyle.DropDownList
        for code, name in LANGS:
            self.cmb_lang.Items.Add(name)
        self.cmb_lang.SelectedIndex = [c for c, n in LANGS].index(_LANG[0])
        self.cmb_lang.Location = Point(75, 486)
        self.cmb_lang.Width = 120
        self.cmb_lang.SelectedIndexChanged += self.on_language
        self.Controls.Add(self.cmb_lang)
        self._btn(self, "close", 420, 481, 100, 34, self.on_exit)

        # --- log ---
        lab = Label()
        lab.Location = Point(530, 10)
        lab.Font = Font(lab.Font, FontStyle.Bold)
        lab.AutoSize = True
        self.Controls.Add(lab)
        self._reg(lab, "log")
        self.box = RichTextBox()
        self.box.Location = Point(530, 30)
        self.box.Size = Size(340, 486)
        self.box.ReadOnly = True
        self.box.BackColor = Color.White
        self.box.ScrollBars = RichTextBoxScrollBars.Vertical
        self.Controls.Add(self.box)

    def _apply_texts(self):
        self.Text = ("pySolex-Scan  v" + VERSION + "  –  " + T("title") + "  –  © 2026 " + AUTHOR
                     + "  (" + T("credit") + ")")
        for ctl, key in self._tx:
            ctl.Text = T(key)
        idx = self.cmb_mode.SelectedIndex
        self.cmb_mode.Items.Clear()
        for k in ("mode0", "mode1", "mode2"):
            self.cmb_mode.Items.Add(T(k))
        self.cmb_mode.SelectedIndex = idx if idx is not None and idx >= 0 else 0

    def on_language(self, sender, args):
        code = LANGS[self.cmb_lang.SelectedIndex][0]
        save_language(code)
        self._apply_texts()
        self.log(T("lang_set"))

    # ---------------- utilities ----------------
    def log(self, text, color=None):
        start = self.box.TextLength
        self.box.AppendText(time.strftime("%H:%M:%S ") + text + "\n")
        if color is not None:
            self.box.Select(start, self.box.TextLength - start)
            self.box.SelectionColor = color
            self.box.Select(self.box.TextLength, 0)
        self.box.ScrollToCaret()

    def warn(self, text):
        self.log(text, Color.DarkOrange)

    def err(self, text):
        self.log(text, Color.Red)

    def mount(self):
        try:
            m = _sc().Mounts.SelectedMount
            if m is not None and m.Connected:
                return m
        except Exception:
            pass
        return None

    def camera(self):
        return _sc().SelectedCamera

    def optics(self):
        return (to_float(self.t_ftel.Text, CFG["f_tel"]),
                to_float(self.t_fcol.Text, CFG["f_col"]),
                to_float(self.t_fcam.Text, CFG["f_cam"]))

    def pixel_um(self):
        # SharpCap reports the pixel size already multiplied by the binning
        return float(self.camera().PixelSize.Height)

    def _report_mount(self):
        m = self.mount()
        if m is None:
            self.warn(T("no_mount"))
        else:
            try:
                self.log(T("mount_info") % (m, m.Tracking))
            except Exception:
                self.log(T("mount_ok"))

    def _move(self, axis, rate):
        m = self.mount()
        if m is None:
            self.err(T("mount_nc"))
            return False
        m.MoveAxis(axis, rate)
        return True

    def _halt_ra(self):
        """Stops RA only: through ASCOM Device Hub each MoveAxis call can block for seconds."""
        m = self.mount()
        if m is None:
            return
        try:
            m.MoveAxis(0, 0)
        except Exception as ex:
            self.err(str(ex))
        try:
            if self.saved_tracking and not m.Tracking:
                m.Tracking = True
        except Exception:
            pass

    def _halt_mount(self):
        self._halt_ra()
        m = self.mount()
        if m is None:
            return
        try:
            m.MoveAxis(1, 0)
        except Exception:
            pass
        try:
            if m.Slewing:
                m.Stop()
        except Exception:
            pass

    # ---------------- centering ----------------
    def nudge(self, axis, sign):
        if self.camera().Capturing or self.phase is not None:
            self.warn(T("rec_running"))
            return
        v = to_float(self.t_center.Text, CFG["center_rate"])
        if axis == 0:
            cmd = v * self.sgn["RA+" if sign < 0 else "RA-"]
        else:
            cmd = sign * v
        if self._move(axis, cmd):
            name = {(0, -1): T("RA+"), (0, 1): T("RA-"), (1, 1): "DEC+", (1, -1): "DEC−"}[(axis, sign)]
            self.log(T("moving") % (name, v))

    # ---------------- planning ----------------
    def on_plan(self, sender, args):
        cam = self.camera()
        if cam.Capturing or self.phase is not None:
            self.warn(T("rec_running"))
            return
        sc = _sc()
        try:
            self.test_created_settings = not sc.Settings.CreateCameraSettingsFile
            if self.test_created_settings:
                sc.Settings.CreateCameraSettingsFile = True
                sc.Settings.Save()
        except Exception:
            self.test_created_settings = False
        self.btn_plan.BackColor = Color.Gold
        self._free_frame_rate()
        self.log(T("fps_test") % CFG["test_s"])
        cam.PrepareToCapture()
        cam.RunCapture()
        self.t_start = time.time()
        self.timer_mode = "plan"
        self.timer.Interval = int(1000 * CFG["test_s"])
        self.timer.Start()

    def _finish_plan(self):
        sc = _sc()
        cam = self.camera()
        cam.StopCapture()
        try:
            sc.ShowNotification(None)
        except Exception:
            pass
        self.btn_plan.BackColor = SystemColors.Control
        path = sc.GetLastCaptureFilename()
        settings = os.path.splitext(path)[0] + ".CameraSettings.txt"
        fps = None
        try:
            fps = read_actual_fps(settings)
        except Exception as ex:
            self.err(T("fps_read_err") + str(ex))
        for p in (path, settings):
            try:
                os.remove(p)
            except Exception:
                pass
        if self.test_created_settings:
            try:
                sc.Settings.CreateCameraSettingsFile = False
                sc.Settings.Save()
            except Exception:
                pass
        if not fps:
            self.err(T("fps_missing"))
            return
        self.fps = fps
        if self.cal is None:
            self.log(T("cal_start"), Color.Blue)
            self.cal_v = {}
            self.levels = (None, None)
            self._run(([("dec", None)] if self.chk_dec.Checked else []) + [("pos", "RA-"), ("cal", "RA+"), ("cal", "RA-"), ("center", "RA+")])
        else:
            self._choose_speed()

    def _rates(self):
        try:
            return parse_rates(self.t_rates.Text)
        except Exception:
            self.err(T("bad_rates"))
            return []

    def _choose_speed(self):
        eph = solar_ephemeris(julian_day_utc())
        f_tel, f_col, f_cam = self.optics()
        scale = image_scale(self.pixel_um(), f_tel, f_col, f_cam)
        m = re.search(r"slit\s*(\d+(?:[.,]\d+)?)", self.t_ins.Text, re.I)
        slit = to_float(m.group(1), CFG["slit_um"]) if m else CFG["slit_um"]
        step = scan_step(scale, slit, f_tel)
        sky = SIDEREAL * math.cos(eph["dec"])          # arcsec/s at 1x
        target = step * self.fps / sky
        self.log(T("plan_info") % (self.fps, scale, eph["diam"], eph["diam"] / scale,
                                   math.degrees(eph["dec"])))
        self.log(T("step_info") % (step, target))
        self.t_rate.Text = "%.1f" % min(target, 8.0)
        self.plan = dict(step=step, sky=sky)
        fastest = 0.0
        for d in ("RA+", "RA-"):
            ch = self._command(d)
            if ch is None:
                self.err(T("bad_speed"))
                self.plan = None
                return
            fastest = max(fastest, ch[1])
            self.log(T("choice") % (T(d), ch[0], ch[1], eph["diam"] / (sky * ch[1])), Color.DarkGreen)
        if target < 3.0:
            self.warn(T("expo_tip") % (self.fps, 1000.0 * step / (4.0 * sky)))
        self._set_frame_limit(fastest * sky / step)

    def _command(self, direction):
        """(command, real speed) for the speed typed in the window."""
        v = to_float(self.t_rate.Text, 0.0)
        if v <= 0 or self.cal is None:
            return None
        return choose_rate(self._rates(), v, self.cal[0], self.cal[1], direction,
                           self.measured)

    def _free_frame_rate(self):
        """Removes the limit set by a previous plan, otherwise the test would measure the limit."""
        try:
            ctl = self.camera().Controls.FrameRateLimit
            best, best_v = None, -1.0
            for val in ctl.AvailableValues:
                m = re.search(r"\d+(?:[.,]\d+)?", str(val))
                v = float(m.group(0).replace(",", ".")) if m else 1e9
                if v > best_v:
                    best, best_v = val, v
            if best is not None:
                ctl.Value = best
        except Exception:
            pass

    def _set_frame_limit(self, target):
        try:
            ctl = self.camera().Controls.FrameRateLimit
            best, best_v = None, None
            for val in ctl.AvailableValues:
                m = re.search(r"\d+(?:[.,]\d+)?", str(val))
                if not m:
                    continue
                v = float(m.group(0).replace(",", "."))
                if v >= target and (best_v is None or v < best_v):
                    best, best_v = val, v
            if best is None:
                self.warn(T("no_limit"))
                return
            ctl.Value = best
            self.log(T("limit_set") % best)
        except Exception as ex:
            self.warn(T("limit_manual") % (target, ex))

    # ---------------- passes over the Sun ----------------
    def _on_frame(self, sender, args):
        """Camera thread: keeps the mean of ~10 frames per second. Must never raise."""
        try:
            now = time.time()
            if now - self.t_sample < 0.09:
                return
            self.t_sample = now
            st = args.Frame.GetStats()
            try:
                mean = float(st.Item1)
            except Exception:
                mean = float(st[0])
            self.last = (now, mean)
            if self.phase is not None:
                self.samples.append(self.last)
        except Exception:
            pass
        if self.want_prof:
            try:
                if self.prof is None or now - self.prof[0] > 0.25:
                    self.prof = self._profile(args.Frame, now)
            except Exception as ex:
                self.prof_err = str(ex)

    def _profile(self, frame, now, n=48):
        """Mean brightness of n vertical strips of the frame."""
        try:
            w, h = int(frame.Info.Width), int(frame.Info.Height)
        except Exception:
            m = re.findall(r"\d+", str(self.camera().Controls.Resolution.Value))
            w, h = int(m[0]), int(m[1])
        sw = (w // n) // 8 * 8 or w // n
        out = []
        for i in range(n):
            cut = frame.CutROI(Rectangle(i * sw, 0, sw, h))
            try:
                st = cut.GetStats()
                try:
                    out.append(float(st.Item1))
                except Exception:
                    out.append(float(st[0]))
            finally:
                cut.Release()
        return (now, out, w, sw * n)

    def _watch_on(self):
        self._watch_off()
        try:
            cam = self.camera()
            cam.FrameCaptured += self._on_frame
            self.watch_cam = cam
        except Exception as ex:
            self.err(str(ex))

    def _watch_off(self):
        if self.watch_cam is not None:
            try:
                self.watch_cam.FrameCaptured -= self._on_frame
            except Exception:
                pass
            self.watch_cam = None

    def _run(self, queue):
        """Runs a list of passes: pos (center -> outside), cal (crosses, measuring the speed),
        scan (crosses, recording), back (crosses), center (outside -> center)."""
        m = self.mount()
        if m is None:
            self.err(T("mount_nc"))
            return
        try:
            self.saved_tracking = bool(m.Tracking)
        except Exception:
            self.saved_tracking = True
        if self.watch_cam is None:
            self._watch_on()
        self.queue = list(queue)
        self.scan_no = 0
        self.scan_n = len([q for q in queue if q[0] == "scan"])
        self._next_pass()

    # ---------------- Dec centering ----------------
    def _halt_dec(self):
        m = self.mount()
        if m is None:
            return
        try:
            m.MoveAxis(1, 0)
        except Exception as ex:
            self.err(str(ex))
        try:
            if self.saved_tracking and not m.Tracking:
                m.Tracking = True
        except Exception:
            pass

    def _dec_begin(self):
        self.log(T("dec_start"), Color.Blue)
        f_tel, f_col, f_cam = self.optics()
        self.d_scale = image_scale(self.pixel_um(), f_tel, f_col, f_cam)
        self.d_disc = solar_ephemeris(julian_day_utc())["diam"] / self.d_scale
        self.d_moving = False
        self.d_tries = 0
        self.d_rev = 0
        self.d_t0 = time.time()
        self.d_seen = self.d_t0       # last time the band was measured
        self.d_used = self.d_t0       # only profiles newer than this are used
        self.prof = None
        self.prof_err = None
        self.want_prof = True
        self.phase = "dec"
        self._tick_in(150, "dec")

    def _dec_end(self, key=None):
        self.want_prof = False
        if key is not None:
            self.err(T(key) + (" [%s]" % self.prof_err if self.prof_err else ""))
            self._abort()
            return
        self.phase = "wait"
        self._tick_in(500, "next")

    def _dec_tick(self):
        if self.phase != "dec":
            return
        self.samples = []
        now = time.time()
        p = self.prof
        off = None
        if p is not None and p[0] > self.d_used:
            self.d_used = p[0]
            off = band_offset(p[1], p[3], self.d_disc)
            if off is not None:
                off += 0.5 * (p[3] - p[2])        # strips may not reach the right border
        if off is None:
            if now - self.d_seen > (2.5 if self.d_moving else 6.0):
                if self.d_moving:
                    self._halt_dec()
                self._dec_end("dec_none")
                return
            self._tick_in(100, "dec")
            return
        self.d_seen = now
        tol = CFG["dec_tol"] * p[2]
        if not self.d_moving:
            if abs(off) <= tol:
                self.log(T("dec_ok") % off, Color.DarkGreen)
                self._dec_end()
                return
            if self.d_tries >= 10:
                self._dec_end("dec_fail")
                return
            self.d_tries += 1
            asec = abs(off) * self.d_scale
            v = 4.0 if asec > 300 else 2.0
            self.log(T("dec_off") % (off, off * self.d_scale))
            self.d_start = off
            self.d_stop = max(0.5 * tol, 0.5 * v * SIDEREAL / self.d_scale)   # stopping takes time
            self.d_moving = True
            try:
                self.mount().MoveAxis(1, v * self.dec_sgn * (1.0 if off > 0 else -1.0))
            except Exception as ex:
                self.err(str(ex))
                self._abort()
                return
            self.d_t0 = time.time()
            self.d_seen = self.d_t0
            self._tick_in(100, "dec")
            return
        going = off if self.d_start > 0 else -off         # distance still to go
        wrong = going > abs(self.d_start) + max(tol, 45.0 / self.d_scale)
        if going <= self.d_stop or wrong:
            self._halt_dec()
            self.d_moving = False
            if wrong:
                self.d_rev += 1
                if self.d_rev > 2:
                    self._dec_end("dec_fail")
                    return
                self.dec_sgn = -self.dec_sgn
                self.warn(T("dec_rev"))
            self.d_used = time.time() + 1.0               # lets the mount settle
            self.d_seen = self.d_used
        elif now - self.d_t0 > 60.0:
            self._halt_dec()
            self._dec_end("dec_fail")
            return
        self._tick_in(100, "dec")

    def _abort(self):
        """Stops everything; the recording is closed first because stopping the mount is slow."""
        self.timer.Stop()
        self.timer_mode = None
        self.phase = None
        self.want_prof = False
        self.queue = []
        self._stop_recording()
        self._halt_mount()

    def _next_pass(self):
        if not self.queue:
            self.phase = None
            self.log(T("seq_done"), Color.DarkGreen)
            if len(self.cal_v) == 2 and self.cal is None:
                self._finish_cal()
            return
        phase, d = self.queue.pop(0)
        if phase == "dec":
            self._dec_begin()
            return
        eph = solar_ephemeris(julian_day_utc())
        t1 = eph["diam"] / (SIDEREAL * math.cos(eph["dec"]))      # s for one diameter at real 1x
        if phase == "scan":
            ch = self._command(d)
            if ch is None:
                self.err(T("bad_speed"))
                self._abort()
                return
            c, real = ch
        else:
            c = to_float(self.t_ret.Text, CFG["return_rate"])
            c = max(c, CFG["start_rate"])
            if phase in ("pos", "cal"):
                c = CFG["start_rate"]           # 4x: the +-1x of the tracking is easy to measure
            real = c
            if self.cal is not None:
                real = self.cal[0] * c + self.cal[1] * (1.0 if d == "RA-" else -1.0)
        self.p_cmd, self.p_real, self.p_dir = c, real, d
        self.p_disc = t1 / real                                  # expected time per diameter
        marg = max(0.02, to_float(self.t_marg.Text, 100 * CFG["margin"]) / 100.0)
        if phase != "scan":
            marg = CFG["start_margin"]
        self.p_marg = marg * self.p_disc
        self.p_max = (3.0 if phase == "scan" else 2.5) * self.p_disc + 15.0
        if phase == "scan":
            self.scan_no += 1
            self.log(T("seq_item") % (self.scan_no, self.scan_n, T(d), self.p_disc), Color.Blue)
            cam = self.camera()
            cam.PrepareToCapture()
            cam.RunCapture()
            self.scan_dir = d
            self.t_start = time.time()
        elif phase == "center":
            self.log(T("recentering"))
        elif phase in ("pos", "back"):
            self.log(T("positioning" if phase == "pos" else "back"))
        lo, hi = self.levels
        if phase == "pos":
            lo, hi = None, None             # fresh levels: the exposure may have changed
        self.samples = []
        self.watch = EdgeWatch(time.time(), max(0.4, 0.03 * self.p_disc), lo, hi)
        self.watch.seen_disc = phase == "pos"
        self.phase = phase
        try:
            self.mount().MoveAxis(0, c * self.sgn[d])
        except Exception as ex:
            self.err(str(ex))
            self._abort()
            return
        self.p_t0 = time.time()
        self.p_gap = 0.0
        self.p_lastframe = self.p_t0
        self._tick_in(100, "pass")

    def _tick_in(self, ms, mode):
        self.timer_mode = mode
        self.timer.Interval = ms
        self.timer.Start()

    def _pass_tick(self):
        if self.phase is None:
            return
        now = time.time()
        data, self.samples = self.samples, []
        w = self.watch
        for t, b in data:
            self.p_gap = max(self.p_gap, t - self.p_lastframe)
            self.p_lastframe = t
            w.add(t, b)
        now_s = w.data[-1][0] if w.data else now
        el = now - self.p_t0
        # short pauses of the camera (slow disk/USB) are tolerated: the mount keeps scanning
        if (not w.data and el > 15.0) or (w.data and now - now_s > 30.0):
            self.err(T("no_live"))
            self._abort()
            return
        if self.phase == "center":
            # from half brightness (0.433 D from the center) to the center
            done = w.t_in is not None and now - w.t_in >= 0.433 * self.p_disc
        else:
            done = w.t_out is not None and now - w.t_mid >= 0.067 * self.p_disc + self.p_marg
        if done:
            self._pass_done()
        elif el > self.p_max:
            self.err(T("no_edge") % el)
            self._abort()
        else:
            self._tick_in(100, "pass")

    def _pass_done(self):
        phase, w, d = self.phase, self.watch, self.p_dir
        self.phase = "wait"
        self._halt_ra()
        if phase != "center":
            self.levels = (w.lo, w.hi)
        real = None
        if w.t_in is not None and w.t_mid is not None and w.t_mid - w.t_in > 0.5:
            eph = solar_ephemeris(julian_day_utc())
            real = 0.866 * eph["diam"] / (SIDEREAL * math.cos(eph["dec"]) * (w.t_mid - w.t_in))
        if phase == "scan":
            self._stop_recording()
            if real:
                self.log(T("real_live") % (real, self.p_real), Color.DarkGreen)
                if abs(real / self.p_real - 1) > 0.12:
                    self.log(T("learned") % (T(d), self.p_cmd, real))
                self.measured[(d, self.p_cmd)] = real
            if self.p_gap > 1.0:
                self.warn(T("stall") % self.p_gap)
        elif phase == "cal":
            if not real:
                self.err(T("cal_bad"))
                self._abort()
                return
            self.cal_v[d] = real
            self.log(T("cal_pass") % (T(d), self.p_cmd, real))
            self.cal_cmd = self.p_cmd
        self._tick_in(1000, "next")             # lets the mount settle

    def _finish_cal(self):
        gain, off, swap = solve_mount(self.cal_v["RA+"], self.cal_v["RA-"], self.cal_cmd)
        if not 0.4 < gain < 2.0 or off > 2.0 or off < -2.0:
            self.err(T("cal_bad"))
            return
        if swap:
            self.sgn = {"RA+": -self.sgn["RA+"], "RA-": -self.sgn["RA-"]}
        self.cal = (gain, off)
        self.measured = {}
        self._choose_speed()

    def _stop_recording(self):
        cam = self.camera()
        if self.scan_dir is None or not cam.Capturing:
            self.scan_dir = None
            return
        cam.StopCapture()
        try:
            _sc().ShowNotification(None)
        except Exception:
            pass
        path = _sc().GetLastCaptureFilename()
        self.log(T("rec_end") % (time.time() - self.t_start, os.path.basename(path)))
        self._post_process(path)
        self.scan_dir = None

    def _post_process(self, path):
        eph = solar_ephemeris(julian_day_utc())
        side = "?"
        try:
            p = str(self.mount().SideOfPier)
            side = {"pierEast": "E", "pierWest": "W", "WestSideLookingEast": "E",
                    "EastSideLookingWest": "W"}.get(p, p[:4])
        except Exception:
            pass
        info = "%s %s v%.2f P%.1f B%.1f" % (self.scan_dir or "-", side, self.p_real, eph["P"], eph["B0"])
        try:
            ser_write_text(path, self.t_obs.Text, self.t_ins.Text + " " + info, self.t_tel.Text)
        except Exception as ex:
            self.warn(T("ser_hdr") + str(ex))
        if self.chk_rename.Checked:
            try:
                stamp = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
                new = os.path.join(os.path.dirname(path), "sun_%s_%s.ser" % (
                    stamp, (self.scan_dir or "x").replace("+", "p").replace("-", "m")))
                os.rename(path, new)
                old_set = os.path.splitext(path)[0] + ".CameraSettings.txt"
                if os.path.exists(old_set):
                    os.rename(old_set, os.path.splitext(new)[0] + ".CameraSettings.txt")
                self.log(T("renamed") + os.path.basename(new))
            except Exception as ex:
                self.warn(T("not_renamed") + str(ex))

    # ---------------- buttons ----------------
    def _ready(self):
        if self.phase is not None or self.timer_mode is not None or self.camera().Capturing:
            self.warn(T("rec_running"))
            return False
        if self.cal is None or self.plan is None:
            self.warn(T("plan_first"))
            return False
        return True

    def _scan_queue(self, dirs):
        opp = {"RA+": "RA-", "RA-": "RA+"}
        q = []
        lo, hi = self.levels
        outside = (self.last is not None and lo is not None and time.time() - self.last[0] < 3.0
                   and self.last[1] < lo + 0.2 * (hi - lo))
        if not outside:
            if self.chk_dec.Checked:
                q.append(("dec", None))
            q.append(("pos", opp[dirs[0]]))
        elif self.chk_dec.Checked:
            self.warn(T("dec_skip"))
        for k, d in enumerate(dirs):
            if k > 0 and dirs[k - 1] == d:
                q.append(("back", opp[d]))
            q.append(("scan", d))
        q.append(("center", opp[dirs[-1]]))
        return q

    def on_single(self, direction):
        if self._ready():
            self._run(self._scan_queue([direction]))

    def on_sequence(self, sender, args):
        if self._ready():
            mode = int(self.cmb_mode.SelectedIndex)
            n = int(self.n_seq.Value)
            self.log(T("seq_start") % (n, T("mode%d" % mode)), Color.Blue)
            self._run(self._scan_queue([seq_direction(mode, k) for k in range(n)]))

    def on_stop(self, sender, args):
        if self.phase is not None:
            self.warn(T("seq_stopped"))
        if self.timer_mode == "plan":
            self._tick_in(1, "plan")
            return
        self._abort()

    def _on_tick(self, sender, args):
        self.timer.Stop()
        mode = self.timer_mode
        self.timer_mode = None
        if mode == "plan":
            self._finish_plan()
        elif mode == "pass":
            self._pass_tick()
        elif mode == "dec":
            self._dec_tick()
        elif mode == "next":
            self._next_pass()

    # ---------------- shutdown ----------------
    def on_exit(self, sender, args):
        self.Close()

    def _on_close(self, sender, args):
        try:
            self._abort()
            self._watch_off()
        except Exception:
            pass


def launch_scan_window():
    w = ScanWindow()
    w.Show()


try:
    _btn_icon = _icon_bitmap(ICON24_PNG, "pySolex_Scan_24.png")
except Exception:
    _btn_icon = None
try:
    SharpCap.AddCustomButton("pySolex-Scan", _btn_icon,          # noqa: F821
                             "pySolex-Scan: Sol'Ex automatic scan", launch_scan_window)
except NameError:
    pass   # outside SharpCap (tests)
