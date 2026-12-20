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
  * Plan: records ~3 s with the current ROI, measures the real frame rate, computes
    the ideal scan speed (1 px per frame), picks the highest FIXED mount speed
    (e.g. OnStep guide rates) that does not exceed it and sets SharpCap's frame-rate limit.
  * Scan RA+ / RA-: starts the SER recording and moves the mount in RA.
      RA+ = WITH the Sun's apparent (diurnal) motion
      RA- = AGAINST the Sun's apparent motion
  * Stop: stops mount and recording, writes the info into the SER header and checks,
    from the movie itself, whether the real speed matched the planned one.
  * Sequence: N automatic scans, either alternating direction, or always in the same
    direction (with / against the apparent motion). In single-direction mode the mount
    returns to the start side at the "return speed" between scans, without recording.
  * N/S/E/W arrows to center the Sun (configurable centering speed).
  * Interface in English, Português, Français or Italiano (selector at the bottom;
    the choice is remembered in pySolex_Scan_language.txt in the APPDATA folder).

Run one script at a time: align with pySolex-Foccus, close it, then open this one.
"""
VERSION = "1.2.1"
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
from System.Drawing import Point, Size, Color, Font, FontStyle, SystemColors, Bitmap, Icon

# ---------------------------------------------------------------------------
#  Default configuration (also editable in the window)
# ---------------------------------------------------------------------------
CFG = dict(
    observer="Luis Andrade",
    instrument="Sol'Ex 2400 l/mm, slit 7 um",
    telescope="Celestron 90 mm, f=500 mm",
    f_tel=500.0,            # mm
    f_col=80.0,             # mm (Sol'Ex collimator)
    f_cam=125.0,            # mm (Sol'Ex camera lens)
    rates="0.25 0.5 1 2 4 8",   # fixed mount speeds (x sidereal), e.g. OnStep guide rates
    center_rate=8.0,        # speed of the centering arrows
    return_rate=8.0,        # speed used to go back between same-direction scans
    margin=0.15,            # fraction of the diameter before and after the disc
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
    "stop":         {"en": "STOP", "pt": "PARAR", "fr": "STOP", "it": "STOP"},
    "speed":        {"en": "Speed ×", "pt": "Veloc. ×", "fr": "Vitesse ×", "it": "Veloc. ×"},
    "ra_note":      {"en": "RA+ = with the Sun's motion", "pt": "AR+ = a favor do movimento do Sol",
                     "fr": "AD+ = dans le sens du Soleil", "it": "AR+ = nel senso del moto del Sole"},
    "g_scan":       {"en": "Scan", "pt": "Varredura", "fr": "Balayage", "it": "Scansione"},
    "plan":         {"en": "1) Plan", "pt": "1) Planejar", "fr": "1) Planifier", "it": "1) Pianificare"},
    "track":        {"en": "+1× (compensate tracking)", "pt": "+1× (compensar acompanhamento)",
                     "fr": "+1× (compenser le suivi)", "it": "+1× (compensare inseguimento)"},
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
    "v_ideal":      {"en": "Ideal speed (1 px/frame): %.2f×", "pt": "Velocidade ideal (1 px/quadro): %.2f×",
                     "fr": "Vitesse idéale (1 px/image) : %.2f×", "it": "Velocità ideale (1 px/frame): %.2f×"},
    "no_fit":       {"en": "No fixed speed fits. Reduce the ROI height or the exposure to increase the frame rate and plan again.",
                     "pt": "Nenhuma velocidade fixa cabe. Diminua a altura da ROI ou a exposição para aumentar a taxa de quadros e planeje de novo.",
                     "fr": "Aucune vitesse fixe ne convient. Réduisez la hauteur de la ROI ou l'exposition pour augmenter la cadence, puis replanifiez.",
                     "it": "Nessuna velocità fissa adatta. Riduci l'altezza della ROI o l'esposizione per aumentare il frame rate e ripianifica."},
    "selected":     {"en": "Selected: %g×  → disc crosses in %.0f s; target %.1f fps",
                     "pt": "Escolhida: %g×  → disco atravessa em %.0f s; alvo %.1f q/s",
                     "fr": "Choisie : %g×  → le disque traverse en %.0f s ; cible %.1f i/s",
                     "it": "Scelta: %g×  → il disco attraversa in %.0f s; obiettivo %.1f fps"},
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
    "scan_started": {"en": "Scan %s started (%s, command %g)",
                     "pt": "Varredura %s iniciada (%s, comando %g)",
                     "fr": "Balayage %s démarré (%s, commande %g)",
                     "it": "Scansione %s avviata (%s, comando %g)"},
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
    "disc":         {"en": "Disc: frames %d → %d of %d; transit %.1f s", "pt": "Disco: quadros %d → %d de %d; passagem %.1f s",
                     "fr": "Disque : images %d → %d sur %d ; passage %.1f s", "it": "Disco: frame %d → %d di %d; transito %.1f s"},
    "incomplete":   {"en": "The movie started or ended with the disc on the slit: measurement unreliable.",
                     "pt": "O filme começou ou terminou com o disco na fenda: medida não confiável.",
                     "fr": "La vidéo commence ou finit avec le disque sur la fente : mesure peu fiable.",
                     "it": "Il filmato inizia o finisce con il disco sulla fenditura: misura non affidabile."},
    "real_speed":   {"en": "Real speed %.2f× (commanded %g×); %.2f px/frame",
                     "pt": "Velocidade real %.2f× (comandada %g×); %.2f px/quadro",
                     "fr": "Vitesse réelle %.2f× (commandée %g×) ; %.2f px/image",
                     "it": "Velocità reale %.2f× (comandata %g×); %.2f px/frame"},
    "factor":       {"en": "  → factor %.2f: disc will come out %s", "pt": "  → fator %.2f: disco sairá %s",
                     "fr": "  → facteur %.2f : disque %s", "it": "  → fattore %.2f: disco risulterà %s"},
    "squashed":     {"en": "squashed", "pt": "achatado", "fr": "aplati", "it": "schiacciato"},
    "stretched":    {"en": "stretched", "pt": "esticado", "fr": "étiré", "it": "allungato"},
    "toggle_1x":    {"en": "Difference ≈ 1×: toggle the '+1×' box.", "pt": "Diferença ≈ 1×: inverta a caixa '+1×'.",
                     "fr": "Différence ≈ 1× : inversez la case '+1×'.", "it": "Differenza ≈ 1×: inverti la casella '+1×'."},
    "no_check":     {"en": "Speed check not performed: ", "pt": "Conferência não realizada: ",
                     "fr": "Vérification non effectuée : ", "it": "Verifica non eseguita: "},
    "plan_first":   {"en": "Plan first (button 1).", "pt": "Faça primeiro o planejamento (botão 1).",
                     "fr": "Planifiez d'abord (bouton 1).", "it": "Pianifica prima (pulsante 1)."},
    "seq_start":    {"en": "Sequence of %d scans – %s.", "pt": "Sequência de %d varreduras – %s.",
                     "fr": "Séquence de %d balayages – %s.", "it": "Sequenza di %d scansioni – %s."},
    "seq_hint":     {"en": "Start with the Sun OUTSIDE the slit, on the side where it will enter (first scan: %s).",
                     "pt": "Comece com o Sol FORA da fenda, do lado por onde ele vai entrar (1ª varredura: %s).",
                     "fr": "Commencez avec le Soleil HORS de la fente, du côté où il va entrer (1er balayage : %s).",
                     "it": "Inizia con il Sole FUORI dalla fenditura, dal lato da cui entrerà (1ª scansione: %s)."},
    "seq_return":   {"en": "Between scans the mount returns at %g× without recording.",
                     "pt": "Entre as varreduras a montagem volta a %g× sem gravar.",
                     "fr": "Entre les balayages, la monture revient à %g× sans enregistrer.",
                     "it": "Tra le scansioni la montatura ritorna a %g× senza registrare."},
    "seq_item":     {"en": "Scan %d/%d (%s): %.0f s", "pt": "Varredura %d/%d (%s): %.0f s",
                     "fr": "Balayage %d/%d (%s) : %.0f s", "it": "Scansione %d/%d (%s): %.0f s"},
    "no_return":    {"en": "Cannot return: mount not connected.", "pt": "Não consigo voltar: montagem não conectada.",
                     "fr": "Retour impossible : monture non connectée.", "it": "Impossibile ritornare: montatura non collegata."},
    "returning":    {"en": "Returning (%s at %g×) for %.1f s...", "pt": "Voltando (%s a %g×) por %.1f s...",
                     "fr": "Retour (%s à %g×) pendant %.1f s...", "it": "Ritorno (%s a %g×) per %.1f s..."},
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
        self.ClientSize = Size(880, 500)
        self.StartPosition = FormStartPosition.CenterScreen
        self.TopMost = True

        self.plan = None          # planning result
        self.scan_dir = None      # "RA+" or "RA-"
        self.t_start = None
        self.seq_total = 0
        self.seq_done = 0
        self.seq_mode = 0
        self.seq_last_dur = 0.0
        self.saved_tracking = None
        self.test_created_settings = False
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
        g1 = self._group("g_center", 10, 8, 250, 200)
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
        g2 = self._group("g_scan", 270, 8, 250, 200)
        self.btn_plan = self._btn(g2, "plan", 10, 20, 110, 32, self.on_plan, True)
        self._lbl(g2, "speed", 128, 26)
        self.t_rate = self._txt(g2, "1", 200, 23, 40)
        self.chk_track = CheckBox()
        self.chk_track.Location = Point(10, 56)
        self.chk_track.AutoSize = True
        g2.Controls.Add(self.chk_track)
        self._reg(self.chk_track, "track")
        self._btn(g2, "scan_with", 10, 78, 110, 40, lambda a, b: self.start_scan("RA+"), True)
        self._btn(g2, "scan_against", 130, 78, 110, 40, lambda a, b: self.start_scan("RA-"), True)
        self._lbl(g2, "sequence", 10, 126)
        self.n_seq = NumericUpDown()
        self.n_seq.Minimum = 2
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

        # --- group: equipment / optics ---
        g3 = self._group("g_equip", 10, 215, 510, 230)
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
        self._lbl(self, "language", 10, 461)
        self.cmb_lang = ComboBox()
        self.cmb_lang.DropDownStyle = ComboBoxStyle.DropDownList
        for code, name in LANGS:
            self.cmb_lang.Items.Add(name)
        self.cmb_lang.SelectedIndex = [c for c, n in LANGS].index(_LANG[0])
        self.cmb_lang.Location = Point(75, 460)
        self.cmb_lang.Width = 120
        self.cmb_lang.SelectedIndexChanged += self.on_language
        self.Controls.Add(self.cmb_lang)
        self._btn(self, "close", 420, 455, 100, 34, self.on_exit)

        # --- log ---
        lab = Label()
        lab.Location = Point(530, 10)
        lab.Font = Font(lab.Font, FontStyle.Bold)
        lab.AutoSize = True
        self.Controls.Add(lab)
        self._reg(lab, "log")
        self.box = RichTextBox()
        self.box.Location = Point(530, 30)
        self.box.Size = Size(340, 460)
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

    def _halt_mount(self):
        m = self.mount()
        if m is None:
            return
        for ax in (0, 1):
            try:
                m.MoveAxis(ax, 0)
            except Exception:
                pass
        try:
            if m.Slewing:
                m.Stop()
        except Exception:
            pass
        if self.saved_tracking is not None:
            try:
                m.Tracking = self.saved_tracking
            except Exception:
                pass

    # ---------------- centering ----------------
    def nudge(self, axis, sign):
        if self.camera().Capturing:
            self.warn(T("rec_running"))
            return
        v = to_float(self.t_center.Text, CFG["center_rate"])
        if self._move(axis, sign * v):
            name = {(0, -1): T("RA+"), (0, 1): T("RA-"), (1, 1): "DEC+", (1, -1): "DEC−"}[(axis, sign)]
            self.log(T("moving") % (name, v))

    # ---------------- planning ----------------
    def on_plan(self, sender, args):
        cam = self.camera()
        if cam.Capturing:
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
        self.log(T("fps_test") % CFG["test_s"])
        cam.PrepareToCapture()
        cam.RunCapture()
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
        eph = solar_ephemeris(julian_day_utc())
        f_tel, f_col, f_cam = self.optics()
        scale = image_scale(self.pixel_um(), f_tel, f_col, f_cam)
        try:
            rates = parse_rates(self.t_rates.Text)
        except Exception:
            self.err(T("bad_rates"))
            return
        p = plan_scan(fps, scale, eph["dec"], eph["diam"], rates)
        self.log(T("plan_info") % (fps, scale, eph["diam"], eph["diam"] / scale, math.degrees(eph["dec"])))
        self.log(T("v_ideal") % p["v_ideal"])
        if p["rate"] is None:
            self.err(T("no_fit"))
            self.plan = None
            return
        self.plan = p
        self.t_rate.Text = "%g" % p["rate"]
        self.log(T("selected") % (p["rate"], p["t_disc"], p["fps_target"]), Color.DarkGreen)
        self._set_frame_limit(p["fps_target"])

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

    # ---------------- scanning ----------------
    def _rate_cmd(self, direction, v):
        """MoveAxis command for a sky speed v (× sidereal) in the given direction."""
        if v <= 0:
            return None
        if direction == "RA+":
            return -(v - 1) if (self.chk_track.Checked and abs(v - 1) > 1e-9) else -v
        return (v + 1) if self.chk_track.Checked else v

    def start_scan(self, direction):
        cam = self.camera()
        if cam.Capturing:
            self.warn(T("rec_running"))
            return False
        v = to_float(self.t_rate.Text, 0.0)
        rate = self._rate_cmd(direction, v)
        if rate is None:
            self.err(T("bad_speed"))
            return False
        m = self.mount()
        if m is None:
            self.err(T("mount_nc"))
            return False
        try:
            self.saved_tracking = m.Tracking
        except Exception:
            self.saved_tracking = None
        cam.PrepareToCapture()
        cam.RunCapture()
        m.MoveAxis(0, rate)
        self.scan_dir = direction
        self.t_start = time.time()
        self.log(T("scan_started") % (T(direction), T("with") if direction == "RA+" else T("against"), rate),
                 Color.Blue)
        return True

    def on_stop(self, sender, args):
        if self.seq_total > 0:
            self.seq_total = 0
            self.timer.Stop()
            self.timer_mode = None
            self.warn(T("seq_stopped"))
        self._end_scan()

    def _end_scan(self):
        self._halt_mount()
        cam = self.camera()
        if not cam.Capturing:
            self.scan_dir = None
            return None
        cam.StopCapture()
        try:
            _sc().ShowNotification(None)
        except Exception:
            pass
        wall = time.time() - (self.t_start or time.time())
        path = _sc().GetLastCaptureFilename()
        self.log(T("rec_end") % (wall, os.path.basename(path)))
        path = self._post_process(path, wall)
        self.scan_dir = None
        return path

    def _post_process(self, path, wall):
        eph = solar_ephemeris(julian_day_utc())
        side = "?"
        try:
            s = str(self.mount().SideOfPier)
            side = {"pierEast": "E", "pierWest": "W", "WestSideLookingEast": "E",
                    "EastSideLookingWest": "W"}.get(s, s[:4])
        except Exception:
            pass
        info = "%s %s v%s P%.1f B%.1f" % (self.scan_dir or "-", side, self.t_rate.Text.strip(),
                                         eph["P"], eph["B0"])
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
                path = new
                self.log(T("renamed") + os.path.basename(new))
            except Exception as ex:
                self.warn(T("not_renamed") + str(ex))
        # speed check
        try:
            curve, stamps = ser_brightness_curve(path)
            tr = disc_transit(curve, stamps)
            f_tel, f_col, f_cam = self.optics()
            scale = image_scale(self.pixel_um(), f_tel, f_col, f_cam)
            v_cmd = to_float(self.t_rate.Text, 0.0)
            chk = check_speed(tr, wall, v_cmd, eph["diam"], eph["dec"], scale)
            self.log(T("disc") % (tr["i_in"], tr["i_out"], tr["n"], chk["t_cross"]))
            if not tr["complete"]:
                self.warn(T("incomplete"))
            if "v_real" in chk:
                msg = T("real_speed") % (chk["v_real"], v_cmd, chk["px_per_frame"])
                k = chk.get("factor")
                if k is not None and abs(k - 1) <= 0.1:
                    self.log(msg + "  → OK", Color.DarkGreen)
                elif k is not None:
                    self.warn(msg + T("factor") % (k, T("squashed") if k > 1 else T("stretched")))
                    if abs((chk["v_real"] - v_cmd) - 1) < 0.25 or abs((v_cmd - chk["v_real"]) - 1) < 0.25:
                        self.warn(T("toggle_1x"))
                else:
                    self.log(msg)
        except Exception as ex:
            self.warn(T("no_check") + str(ex))
        return path

    # ---------------- automatic sequence ----------------
    def on_sequence(self, sender, args):
        if self.plan is None:
            self.warn(T("plan_first"))
            return
        if self.camera().Capturing:
            self.warn(T("rec_running"))
            return
        self.seq_total = int(self.n_seq.Value)
        self.seq_done = 0
        self.seq_mode = int(self.cmb_mode.SelectedIndex)
        first = seq_direction(self.seq_mode, 0)
        self.log(T("seq_start") % (self.seq_total, T("mode%d" % self.seq_mode)), Color.Blue)
        self.log(T("seq_hint") % T(first), Color.Blue)
        if self.seq_mode != 0:
            self.log(T("seq_return") % to_float(self.t_ret.Text, CFG["return_rate"]))
        self._seq_next()

    def _seq_duration(self):
        marg = to_float(self.t_marg.Text, 100 * CFG["margin"]) / 100.0
        v = to_float(self.t_rate.Text, self.plan["rate"])
        eph = solar_ephemeris(julian_day_utc())
        t_disc = eph["diam"] / (SIDEREAL * v * math.cos(eph["dec"]))
        return t_disc * (1 + 2 * marg)

    def _seq_next(self):
        if self.seq_done >= self.seq_total:
            self._seq_finished()
            return
        d = seq_direction(self.seq_mode, self.seq_done)
        if not self.start_scan(d):
            self.seq_total = 0
            return
        dur = self._seq_duration()
        self.seq_last_dur = dur
        self.log(T("seq_item") % (self.seq_done + 1, self.seq_total, T(d), dur))
        self.timer_mode = "seq"
        self.timer.Interval = max(1000, int(1000 * dur))
        self.timer.Start()

    def _start_return(self):
        """Single-direction mode: go back to the start side without recording."""
        v_scan = to_float(self.t_rate.Text, self.plan["rate"])
        v_ret = to_float(self.t_ret.Text, CFG["return_rate"])
        if v_ret <= 0:
            v_ret = v_scan
        d_scan = seq_direction(self.seq_mode, self.seq_done - 1)
        d_back = "RA-" if d_scan == "RA+" else "RA+"
        t_back = return_time(self.seq_last_dur, v_scan, v_ret)
        cmd = self._rate_cmd(d_back, v_ret)
        m = self.mount()
        if m is None or cmd is None:
            self.err(T("no_return"))
            self.seq_total = 0
            return
        try:
            self.saved_tracking = m.Tracking
        except Exception:
            self.saved_tracking = None
        m.MoveAxis(0, cmd)
        self.log(T("returning") % (T(d_back), v_ret, t_back))
        self.timer_mode = "return"
        self.timer.Interval = max(200, int(1000 * t_back))
        self.timer.Start()

    def _seq_finished(self):
        self.seq_total = 0
        self.log(T("seq_done"), Color.DarkGreen)

    def _on_tick(self, sender, args):
        self.timer.Stop()
        mode = self.timer_mode
        self.timer_mode = None
        if mode == "plan":
            self._finish_plan()
        elif mode == "seq":
            self._end_scan()
            self.seq_done += 1
            if self.seq_total <= 0:
                return
            if self.seq_done >= self.seq_total:
                self._seq_finished()
            elif self.seq_mode != 0:
                self._start_return()
            else:
                self.timer_mode = "pause"
                self.timer.Interval = 1500
                self.timer.Start()
        elif mode == "return":
            self._halt_mount()
            if self.seq_total > 0:
                self.timer_mode = "pause"
                self.timer.Interval = 1500
                self.timer.Start()
        elif mode == "pause":
            if self.seq_total > 0:
                self._seq_next()

    # ---------------- shutdown ----------------
    def on_exit(self, sender, args):
        self.Close()

    def _on_close(self, sender, args):
        try:
            self.timer.Stop()
            self.seq_total = 0
            self._end_scan()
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
