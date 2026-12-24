# -*- coding: utf-8 -*-
"""
pySolex-Scan (stand-alone) – automatic scan of the Sol'Ex spectroheliograph for users who
capture with other software (FireCapture, ASICap, SharpCap without scripting, ...).

Copyright (c) 2026 Prof. Dr. Luis Humberto C. Andrade and Sandro Marcio Lima
Grupo de Espectroscopia Óptica e Fototérmica (GEOF) – Universidade Estadual de Mato Grosso do Sul (UEMS),
Dourados-MS, Brazil.  MIT License (see LICENSE).

Developed by L. H. C. Andrade and S. M. Lima with the assistance of the artificial intelligence
Claude (Anthropic).

This program controls only the MOUNT (ASCOM, Windows). Your capture software records the SER:
  * enter the real frame rate of your camera and press "Plan": the program picks the best fixed
    mount speed and tells you the frame-rate limit to set in your capture software;
  * on each scan it beeps and tells you when to START and STOP recording;
  * optionally it finds the newest SER in your capture folder, writes the observation data in its
    header and checks the real scan speed from the movie.
Requirements: Windows, Python 3.8+, ASCOM Platform and the driver of your mount, pywin32.
"""
import os
import re
import io
import sys
import time
import math
import struct
import datetime

VERSION = "1.4.1"
AUTHOR = "L. H. C. Andrade & S. M. Lima"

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
    "learned":      {"en": "Real speed noted: %s command %g× = %.2f×. Next scans will use it.",
                     "pt": "Velocidade real anotada: %s comando %g× = %.2f×. As próximas varreduras vão usá-la.",
                     "fr": "Vitesse réelle notée : %s commande %g× = %.2f×. Utilisée pour les prochains balayages.",
                     "it": "Velocità reale annotata: %s comando %g× = %.2f×. Usata per le prossime scansioni."},
    "not_measured": {"en": "Real mount speed not measured yet: this scan is longer than needed, so that the whole disc is recorded.",
                     "pt": "Velocidade real da montagem ainda não medida: esta varredura é mais longa, para gravar o disco inteiro.",
                     "fr": "Vitesse réelle pas encore mesurée : balayage plus long, pour enregistrer tout le disque.",
                     "it": "Velocità reale non ancora misurata: scansione più lunga, per registrare tutto il disco."},
    "measure_first": {"en": "First do ONE scan with the capture folder set, so that the real mount speed can be measured.",
                     "pt": "Faça antes UMA varredura, com a pasta de captura indicada, para medir a velocidade real da montagem.",
                     "fr": "Faites d'abord UN balayage avec le dossier de capture indiqué, pour mesurer la vitesse réelle.",
                     "it": "Fai prima UNA scansione con la cartella di cattura indicata, per misurare la velocità reale."},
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
    "v_ideal":      {"en": "Ideal speed: %.2f×", "pt": "Velocidade ideal: %.2f×",
                     "fr": "Vitesse idéale : %.2f×", "it": "Velocità ideale: %.2f×"},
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


def scan_step(scale, slit_um, f_tel):
    """Largest useful scan step (arcsec): half the slit width on the sky, but at least 1 px."""
    return max(scale, 0.5 * 206265.0 * slit_um * 1e-3 / f_tel)


class MountSpeeds(object):
    """Real speeds over the Sun, learned from the recorded movies. Many drivers stop the tracking
    during MoveAxis, so that the real speed is command -1x (RA+) or +1x (RA-); others do not,
    and some round the command. Nothing is assumed: until measured, real() returns None."""

    def __init__(self, table=None):
        self.table = dict(table or {})         # {"RA+|2": 1.0}

    @staticmethod
    def key(direction, v):
        return "%s|%g" % (direction, v)

    def learn(self, direction, v, real):
        self.table[self.key(direction, v)] = round(real, 3)

    def offset(self):
        d = []
        for k, real in self.table.items():
            direction, v = k.split("|")
            d.append(float(v) - real if direction == "RA+" else real - float(v))
        if not d:
            return None
        d.sort()
        off = d[len(d) // 2]
        for k in (-1.0, 0.0, 1.0):
            if abs(off - k) < 0.35:
                return k
        return off

    def real(self, direction, v):
        if self.key(direction, v) in self.table:
            return self.table[self.key(direction, v)]
        off = self.offset()
        if off is None:
            return None
        return v - off if direction == "RA+" else v + off


def plan_scan(step, fps, dec, diam, rates, speeds):
    """Highest fixed command whose real speeds do not exceed the ideal one (+10 %) in either
    direction; if there is none, the slowest one that really moves in both directions."""
    sky = SIDEREAL * math.cos(dec)
    v_ideal = step * fps / sky
    if speeds.offset() is None:                # not measured: 2x or more always moves
        ok = [v for v in rates if v >= 2]
        good = [v for v in ok if v <= 1.1 * v_ideal]
        fast = lambda v: v
    else:
        ok = [v for v in rates if min(speeds.real("RA+", v), speeds.real("RA-", v)) >= 0.3]
        fast = lambda v: max(speeds.real("RA+", v), speeds.real("RA-", v))
        good = [v for v in ok if fast(v) <= 1.1 * v_ideal]
    if not ok:
        return dict(v_ideal=v_ideal, rate=None)
    v = max(good) if good else min(ok)
    return dict(v_ideal=v_ideal, rate=v, fps_target=fast(v) * sky / step, t_disc=diam / (sky * fast(v)))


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
    """Finds the frames where the disc enters and leaves the slit (20 % of the height between sky
    and disc: at half height the chord is still long and the disc would look 11-15 % smaller)."""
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
    level = sky + 0.2 * (disc - sky)
    inside = [i for i in range(n) if sm[i] > level]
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
        t = t / 0.98            # chord at 20 % of the brightness -> full diameter
        out["v_real"] = diam / (SIDEREAL * cosd * t)
        out["px_per_frame"] = 0.98 * (diam / scale) / float(max(1, transit["frames"]))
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
#  Stand-alone interface (CPython 3 + tkinter + ASCOM via pywin32)
# ===========================================================================
import json
import glob
import threading

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
except ImportError:          # pragma: no cover
    tk = None

try:
    import winsound
except ImportError:          # not Windows
    winsound = None

SIDEREAL_DEG_S = 360.0 / 86164.0905      # ASCOM MoveAxis uses degrees per second

STR.update({
    "title_sa":     {"en": "pySolex-Scan (stand-alone)", "pt": "pySolex-Scan (independente)",
                     "fr": "pySolex-Scan (autonome)", "it": "pySolex-Scan (autonomo)"},
    "g_mount":      {"en": "Mount (ASCOM)", "pt": "Montagem (ASCOM)", "fr": "Monture (ASCOM)", "it": "Montatura (ASCOM)"},
    "choose":       {"en": "Choose...", "pt": "Escolher...", "fr": "Choisir...", "it": "Scegli..."},
    "connect":      {"en": "Connect", "pt": "Conectar", "fr": "Connecter", "it": "Connetti"},
    "disconnect":   {"en": "Disconnect", "pt": "Desconectar", "fr": "Déconnecter", "it": "Disconnetti"},
    "connected":    {"en": "Connected: %s", "pt": "Conectada: %s", "fr": "Connectée : %s", "it": "Collegata: %s"},
    "not_conn":     {"en": "not connected", "pt": "não conectada", "fr": "non connectée", "it": "non collegata"},
    "ascom_err":    {"en": "ASCOM error: %s", "pt": "Erro ASCOM: %s", "fr": "Erreur ASCOM : %s", "it": "Errore ASCOM: %s"},
    "no_pywin32":   {"en": "pywin32 is not installed (pip install pywin32) or ASCOM Platform is missing.",
                     "pt": "pywin32 não instalado (pip install pywin32) ou ASCOM Platform ausente.",
                     "fr": "pywin32 n'est pas installé (pip install pywin32) ou ASCOM Platform absente.",
                     "it": "pywin32 non installato (pip install pywin32) o ASCOM Platform mancante."},
    "g_camera":     {"en": "Camera (your capture software)", "pt": "Câmera (seu programa de captura)",
                     "fr": "Caméra (votre logiciel de capture)", "it": "Camera (il tuo software di acquisizione)"},
    "fps":          {"en": "Frame rate (fps)", "pt": "Taxa (q/s)", "fr": "Cadence (i/s)", "it": "Frame rate (fps)"},
    "pixel":        {"en": "Pixel µm", "pt": "Pixel µm", "fr": "Pixel µm", "it": "Pixel µm"},
    "binning":      {"en": "Binning", "pt": "Binning", "fr": "Binning", "it": "Binning"},
    "fps_hint":     {"en": "Read the real frame rate in your capture software with the final ROI.",
                     "pt": "Leia a taxa real no seu programa de captura, com a ROI final.",
                     "fr": "Lisez la cadence réelle dans votre logiciel de capture, avec la ROI finale.",
                     "it": "Leggi il frame rate reale nel tuo software di acquisizione, con la ROI finale."},
    "plan_sa":      {"en": "1) Plan", "pt": "1) Planejar", "fr": "1) Planifier", "it": "1) Pianificare"},
    "set_fps":      {"en": "→ In your capture software, limit the frame rate to %.1f fps.",
                     "pt": "→ No seu programa de captura, limite a taxa a %.1f q/s.",
                     "fr": "→ Dans votre logiciel de capture, limitez la cadence à %.1f i/s.",
                     "it": "→ Nel tuo software di acquisizione, limita il frame rate a %.1f fps."},
    "invert":       {"en": "Invert RA direction", "pt": "Inverter sentido de AR", "fr": "Inverser le sens AD",
                     "it": "Inverti senso AR"},
    "autostop":     {"en": "Stop automatically at the end of the disc", "pt": "Parar sozinho no fim do disco",
                     "fr": "Arrêt automatique en fin de disque", "it": "Arresto automatico a fine disco"},
    "preroll":      {"en": "Pre-roll s", "pt": "Antecipação s", "fr": "Pré-départ s", "it": "Pre-avvio s"},
    "pause":        {"en": "Pause s", "pt": "Pausa s", "fr": "Pause s", "it": "Pausa s"},
    "g_ser":        {"en": "SER files", "pt": "Arquivos SER", "fr": "Fichiers SER", "it": "File SER"},
    "folder":       {"en": "Capture folder", "pt": "Pasta de captura", "fr": "Dossier de capture", "it": "Cartella di acquisizione"},
    "browse":       {"en": "...", "pt": "...", "fr": "...", "it": "..."},
    "autocheck":    {"en": "Check the newest SER after each scan", "pt": "Conferir o SER mais novo após cada varredura",
                     "fr": "Vérifier le SER le plus récent après chaque balayage",
                     "it": "Verifica il SER più recente dopo ogni scansione"},
    "check_file":   {"en": "Check a SER...", "pt": "Conferir um SER...", "fr": "Vérifier un SER...", "it": "Verifica un SER..."},
    "start_rec":    {"en": ">>> START recording now in your capture software (%d s) <<<",
                     "pt": ">>> COMECE a gravar agora no seu programa de captura (%d s) <<<",
                     "fr": ">>> DÉMARREZ l'enregistrement dans votre logiciel (%d s) <<<",
                     "it": ">>> AVVIA ora la registrazione nel tuo software (%d s) <<<"},
    "stop_rec":     {"en": ">>> STOP recording <<<", "pt": ">>> PARE a gravação <<<",
                     "fr": ">>> ARRÊTEZ l'enregistrement <<<", "it": ">>> FERMA la registrazione <<<"},
    "mount_move":   {"en": "Mount moving %s at %g× (%.5f °/s)", "pt": "Montagem movendo %s a %g× (%.5f °/s)",
                     "fr": "Monture en mouvement %s à %g× (%.5f °/s)", "it": "Montatura in movimento %s a %g× (%.5f °/s)"},
    "rate_snap":    {"en": "Driver does not accept %.5f °/s; using %.5f °/s.",
                     "pt": "O driver não aceita %.5f °/s; usando %.5f °/s.",
                     "fr": "Le pilote n'accepte pas %.5f °/s ; utilisation de %.5f °/s.",
                     "it": "Il driver non accetta %.5f °/s; uso %.5f °/s."},
    "no_ser":       {"en": "No new SER file found in the capture folder.",
                     "pt": "Nenhum SER novo encontrado na pasta de captura.",
                     "fr": "Aucun nouveau fichier SER dans le dossier de capture.",
                     "it": "Nessun nuovo file SER nella cartella di acquisizione."},
    "checking":     {"en": "Checking %s ...", "pt": "Conferindo %s ...", "fr": "Vérification de %s ...",
                     "it": "Verifica di %s ..."},
    "scan_end":     {"en": "Scan finished (%.1f s).", "pt": "Varredura encerrada (%.1f s).",
                     "fr": "Balayage terminé (%.1f s).", "it": "Scansione terminata (%.1f s)."},
    "dur_info":     {"en": "Planned duration: %.0f s (disc + margins).", "pt": "Duração prevista: %.0f s (disco + margens).",
                     "fr": "Durée prévue : %.0f s (disque + marges).", "it": "Durata prevista: %.0f s (disco + margini)."},
})


def _settings_file():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "pySolex_Scan_standalone.json")


def newest_ser(folder, since):
    """Newest .ser file (searching sub-folders) modified after `since` (epoch s)."""
    best, best_t = None, since
    for p in glob.glob(os.path.join(folder, "**", "*.ser"), recursive=True):
        try:
            t = os.path.getmtime(p)
        except OSError:
            continue
        if t >= best_t:
            best, best_t = p, t
    return best


class AscomMount(object):
    """Thin wrapper over an ASCOM Telescope driver (COM)."""

    def __init__(self, prog_id):
        import win32com.client
        self.prog_id = prog_id
        self.tel = win32com.client.Dispatch(prog_id)
        self.tel.Connected = True
        self.ranges = []
        try:
            for r in self.tel.AxisRates(0):
                self.ranges.append((abs(r.Minimum), abs(r.Maximum)))
        except Exception:
            self.ranges = []

    @staticmethod
    def choose(last=""):
        import win32com.client
        ch = win32com.client.Dispatch("ASCOM.Utilities.Chooser")
        ch.DeviceType = "Telescope"
        return ch.Choose(last or "")

    def name(self):
        try:
            return str(self.tel.Name)
        except Exception:
            return self.prog_id

    def allowed(self, deg_s):
        """Closest rate accepted by the driver (|deg_s| kept inside AxisRates ranges)."""
        a = abs(deg_s)
        if a == 0 or not self.ranges:
            return deg_s
        best, dist = None, None
        for lo, hi in self.ranges:
            v = min(max(a, lo), hi)
            d = abs(v - a)
            if dist is None or d < dist:
                best, dist = v, d
        return best if deg_s > 0 else -best

    def move_ra(self, deg_s):
        self.tel.MoveAxis(0, deg_s)

    def move_dec(self, deg_s):
        self.tel.MoveAxis(1, deg_s)

    def halt(self):
        for ax in (0, 1):
            try:
                self.tel.MoveAxis(ax, 0.0)
            except Exception:
                pass

    @property
    def tracking(self):
        try:
            return bool(self.tel.Tracking)
        except Exception:
            return None

    def close(self):
        self.halt()
        try:
            self.tel.Connected = False
        except Exception:
            pass


class StandaloneApp(object):
    def __init__(self, root, mount_factory=AscomMount):
        self.root = root
        self.mount_factory = mount_factory
        self.mount = None
        self.plan = None
        self.scan_dir = None
        self.t_start = None
        self.seq_total = 0
        self.seq_done = 0
        self.seq_mode = 0
        self.seq_last_dur = 0.0
        self.job = None
        self.widgets = []          # (widget, key) for translation
        self.st = self._load()
        self.speeds = MountSpeeds(self.st.get("speeds"))
        _LANG[0] = self.st.get("lang", _LANG[0])
        self._build()
        self._apply_texts()
        self.log(T("ready") % VERSION)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------------- settings ----------------
    def _load(self):
        d = dict(lang="en", prog_id="", fps="60", pixel="2.4", binning="2", f_tel=str(CFG["f_tel"]),
                 f_col=str(CFG["f_col"]), f_cam=str(CFG["f_cam"]), rates=CFG["rates"],
                 center=str(CFG["center_rate"]), ret=str(CFG["return_rate"]), margin="15",
                 observer=CFG["observer"], instrument=CFG["instrument"], telescope=CFG["telescope"],
                 folder="", preroll="3", pause="5", invert=False, autostop=True, autocheck=True)
        try:
            with open(_settings_file(), "r", encoding="utf-8") as f:
                d.update(json.load(f))
        except Exception:
            pass
        return d

    def _save(self):
        d = dict(lang=_LANG[0], prog_id=self.st.get("prog_id", ""))
        for k, var in self.vars.items():
            d[k] = var.get()
        d["speeds"] = self.speeds.table
        try:
            with open(_settings_file(), "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1, ensure_ascii=False)
        except Exception:
            pass

    # ---------------- construction ----------------
    def _t(self, w, key, attr="text"):
        self.widgets.append((w, key, attr))
        return w

    def _lab(self, parent, key, r, c, **kw):
        w = ttk.Label(parent)
        w.grid(row=r, column=c, sticky="w", padx=3, pady=2, **kw)
        return self._t(w, key)

    def _ent(self, parent, var, r, c, width=8, **kw):
        w = ttk.Entry(parent, textvariable=var, width=width)
        w.grid(row=r, column=c, sticky="w", padx=3, pady=2, **kw)
        return w

    def _btn(self, parent, key, cmd, r, c, **kw):
        w = ttk.Button(parent, command=cmd)
        w.grid(row=r, column=c, sticky="we", padx=3, pady=2, **kw)
        return self._t(w, key)

    def _frame(self, parent, key, r, c, **kw):
        f = ttk.LabelFrame(parent)
        f.grid(row=r, column=c, sticky="nwe", padx=5, pady=4, **kw)
        return self._t(f, key)

    def _build(self):
        st = self.st
        self.vars = {}
        for k in ("fps", "pixel", "binning", "f_tel", "f_col", "f_cam", "rates", "center", "ret", "margin",
                  "observer", "instrument", "telescope", "folder", "preroll", "pause"):
            self.vars[k] = tk.StringVar(value=str(st.get(k, "")))
        for k in ("invert", "autostop", "autocheck"):
            self.vars[k] = tk.BooleanVar(value=bool(st.get(k)))
        self.v_rate = tk.StringVar(value="1")
        self.v_nseq = tk.StringVar(value="10")

        left = ttk.Frame(self.root)
        left.grid(row=0, column=0, sticky="nw")
        right = ttk.Frame(self.root)
        right.grid(row=0, column=1, sticky="nsew")
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)

        # mount
        fm = self._frame(left, "g_mount", 0, 0, columnspan=2)
        self._btn(fm, "choose", self.on_choose, 0, 0)
        self.b_conn = self._btn(fm, "connect", self.on_connect, 0, 1)
        self.l_mount = ttk.Label(fm, text="")
        self.l_mount.grid(row=1, column=0, columnspan=3, sticky="w", padx=3)

        # centering
        fc = self._frame(left, "g_center", 1, 0)
        ttk.Button(fc, text="DEC+", width=6, command=lambda: self.nudge(1, +1)).grid(row=0, column=1)
        self._t(ttk.Button(fc, width=6, command=lambda: self.nudge(0, -1)), "RA+").grid(row=1, column=0)
        self._t(tk.Button(fc, width=6, bg="#f08080", command=self.on_stop), "stop").grid(row=1, column=1)
        self._t(ttk.Button(fc, width=6, command=lambda: self.nudge(0, +1)), "RA-").grid(row=1, column=2)
        ttk.Button(fc, text="DEC−", width=6, command=lambda: self.nudge(1, -1)).grid(row=2, column=1)
        self._lab(fc, "speed", 3, 0)
        self._ent(fc, self.vars["center"], 3, 1, 5)
        self._lab(fc, "ra_note", 4, 0, columnspan=3)

        # camera
        fk = self._frame(left, "g_camera", 1, 1)
        self._lab(fk, "fps", 0, 0)
        self._ent(fk, self.vars["fps"], 0, 1, 7)
        self._lab(fk, "pixel", 1, 0)
        self._ent(fk, self.vars["pixel"], 1, 1, 7)
        self._lab(fk, "binning", 2, 0)
        self._ent(fk, self.vars["binning"], 2, 1, 7)
        w = ttk.Label(fk, wraplength=210, foreground="#555")
        w.grid(row=3, column=0, columnspan=2, sticky="w", padx=3)
        self._t(w, "fps_hint")

        # scan
        fs = self._frame(left, "g_scan", 2, 0, columnspan=2)
        self._btn(fs, "plan_sa", self.on_plan, 0, 0)
        self._lab(fs, "speed", 0, 1)
        self._ent(fs, self.v_rate, 0, 2, 5)
        self._t(ttk.Checkbutton(fs, variable=self.vars["invert"]), "invert").grid(row=1, column=2, columnspan=2, sticky="w")
        self._t(ttk.Checkbutton(fs, variable=self.vars["autostop"]), "autostop").grid(row=2, column=0, columnspan=4, sticky="w")
        self._btn(fs, "scan_with", lambda: self.start_scan("RA+"), 3, 0, columnspan=2)
        self._btn(fs, "scan_against", lambda: self.start_scan("RA-"), 3, 2, columnspan=2)
        self._lab(fs, "preroll", 4, 0)
        self._ent(fs, self.vars["preroll"], 4, 1, 5)
        self._lab(fs, "pause", 4, 2)
        self._ent(fs, self.vars["pause"], 4, 3, 5)
        self._lab(fs, "sequence", 5, 0)
        ttk.Spinbox(fs, from_=2, to=99, textvariable=self.v_nseq, width=5).grid(row=5, column=1, sticky="w")
        self.cmb_mode = ttk.Combobox(fs, state="readonly", width=38)
        self.cmb_mode.grid(row=6, column=0, columnspan=4, sticky="we", padx=3)
        self._btn(fs, "start", self.on_sequence, 5, 2, columnspan=2)
        self._lab(fs, "ret", 7, 0)
        self._ent(fs, self.vars["ret"], 7, 1, 5)

        # equipment
        fe = self._frame(left, "g_equip", 3, 0, columnspan=2)
        for i, k in enumerate(("observer", "instrument", "telescope")):
            self._lab(fe, k, i, 0)
            self._ent(fe, self.vars[k], i, 1, 40, columnspan=5)
        for j, k in enumerate(("f_tel", "f_col", "f_cam")):
            self._lab(fe, k, 3, 2 * j)
            self._ent(fe, self.vars[k], 3, 2 * j + 1, 6)
        self._lab(fe, "rates", 4, 0, columnspan=2)
        self._ent(fe, self.vars["rates"], 4, 2, 18, columnspan=3)
        self._lab(fe, "margin", 5, 0, columnspan=2)
        self._ent(fe, self.vars["margin"], 5, 2, 6)

        # SER
        fr = self._frame(left, "g_ser", 4, 0, columnspan=2)
        self._lab(fr, "folder", 0, 0)
        self._ent(fr, self.vars["folder"], 0, 1, 32)
        self._btn(fr, "browse", self.on_folder, 0, 2)
        self._t(ttk.Checkbutton(fr, variable=self.vars["autocheck"]), "autocheck").grid(row=1, column=0, columnspan=3, sticky="w")
        self._btn(fr, "check_file", self.on_check_file, 2, 0)

        # language
        fl = ttk.Frame(left)
        fl.grid(row=5, column=0, columnspan=2, sticky="w", padx=5, pady=4)
        self._lab(fl, "language", 0, 0)
        self.cmb_lang = ttk.Combobox(fl, state="readonly", width=12, values=[n for c, n in LANGS])
        self.cmb_lang.current([c for c, n in LANGS].index(_LANG[0]))
        self.cmb_lang.grid(row=0, column=1)
        self.cmb_lang.bind("<<ComboboxSelected>>", self.on_language)

        # log
        self._t(ttk.Label(right, font=("Segoe UI", 10, "bold")), "log").pack(anchor="w", padx=5, pady=(6, 0))
        self.txt = tk.Text(right, width=58, height=40, wrap="word")
        self.txt.pack(fill="both", expand=True, padx=5, pady=5)
        for tag, col in (("blue", "blue"), ("green", "dark green"), ("orange", "dark orange"), ("red", "red"),
                         ("big", "purple")):
            self.txt.tag_configure(tag, foreground=col)
        self.txt.tag_configure("big", font=("Segoe UI", 11, "bold"))
        self._update_mount_label()

    def _apply_texts(self):
        self.root.title(T("title_sa") + "  v" + VERSION + "  –  © 2026 " + AUTHOR + "  (" + T("credit") + ")")
        for w, key, attr in self.widgets:
            try:
                w.configure(**{attr: T(key)})
            except Exception:
                pass
        idx = self.cmb_mode.current() if self.cmb_mode.get() else 0
        self.cmb_mode.configure(values=[T("mode0"), T("mode1"), T("mode2")])
        self.cmb_mode.current(max(0, idx))
        self.b_conn.configure(text=T("disconnect") if self.mount else T("connect"))
        self._update_mount_label()

    def on_language(self, event=None):
        _LANG[0] = LANGS[self.cmb_lang.current()][0]
        self._apply_texts()
        self._save()
        self.log(T("lang_set"))

    # ---------------- log ----------------
    def log(self, text, tag=None):
        self.txt.insert("end", time.strftime("%H:%M:%S ") + text + "\n", tag or ())
        self.txt.see("end")

    def warn(self, text):
        self.log(text, "orange")

    def err(self, text):
        self.log(text, "red")

    def beep(self, n=1):
        if winsound is None:
            return
        try:
            for _ in range(n):
                winsound.Beep(1200, 150)
        except Exception:
            pass

    # ---------------- mount ----------------
    def _update_mount_label(self):
        self.l_mount.configure(text=(T("connected") % self.mount.name()) if self.mount else T("not_conn"))

    def on_choose(self):
        try:
            pid = AscomMount.choose(self.st.get("prog_id", ""))
            if pid:
                self.st["prog_id"] = pid
                self._save()
                self.log("ASCOM: " + pid)
        except Exception as ex:
            self.err(T("no_pywin32") + " (%s)" % ex)

    def on_connect(self):
        if self.mount:
            self.on_stop()
            self.mount.close()
            self.mount = None
        else:
            pid = self.st.get("prog_id", "")
            if not pid:
                self.on_choose()
                pid = self.st.get("prog_id", "")
                if not pid:
                    return
            try:
                self.mount = self.mount_factory(pid)
                self.log(T("mount_info") % (self.mount.name(), self.mount.tracking))
            except Exception as ex:
                self.mount = None
                self.err(T("ascom_err") % ex)
        self.b_conn.configure(text=T("disconnect") if self.mount else T("connect"))
        self._update_mount_label()

    def _ra_deg_s(self, direction, v):
        """Signed ASCOM rate (deg/s) for a sky speed v (× sidereal) in the given direction."""
        x = -v if direction == "RA+" else v
        if self.vars["invert"].get():
            x = -x
        return x * SIDEREAL_DEG_S

    def _move_ra(self, direction, v):
        want = self._ra_deg_s(direction, v)
        got = self.mount.allowed(want)
        if abs(got - want) > 1e-7:
            self.warn(T("rate_snap") % (want, got))
        self.mount.move_ra(got)
        self.log(T("mount_move") % (T(direction), v, got))

    def nudge(self, axis, sign):
        if not self.mount:
            self.err(T("mount_nc"))
            return
        v = to_float(self.vars["center"].get(), CFG["center_rate"])
        try:
            if axis == 0:
                self._move_ra("RA+" if sign < 0 else "RA-", v)
            else:
                self.mount.move_dec(self.mount.allowed(sign * v * SIDEREAL_DEG_S))
                self.log(T("moving") % ("DEC+" if sign > 0 else "DEC−", v))
        except Exception as ex:
            self.err(T("ascom_err") % ex)

    # ---------------- planning ----------------
    def _scale(self):
        pix = to_float(self.vars["pixel"].get(), 2.4) * max(1.0, to_float(self.vars["binning"].get(), 1))
        return image_scale(pix, to_float(self.vars["f_tel"].get(), CFG["f_tel"]),
                           to_float(self.vars["f_col"].get(), CFG["f_col"]),
                           to_float(self.vars["f_cam"].get(), CFG["f_cam"]))

    def on_plan(self):
        fps = to_float(self.vars["fps"].get(), 0)
        if fps <= 0:
            self.err(T("fps_missing"))
            return
        try:
            rates = parse_rates(self.vars["rates"].get())
        except Exception:
            self.err(T("bad_rates"))
            return
        eph = solar_ephemeris(julian_day_utc())
        scale = self._scale()
        m = re.search(r"slit\s*(\d+(?:[.,]\d+)?)", self.vars["instrument"].get(), re.I)
        slit = to_float(m.group(1), 7.0) if m else 7.0
        step = scan_step(scale, slit, to_float(self.vars["f_tel"].get(), CFG["f_tel"]))
        p = plan_scan(step, fps, eph["dec"], eph["diam"], rates, self.speeds)
        self.log(T("plan_info") % (fps, scale, eph["diam"], eph["diam"] / scale, math.degrees(eph["dec"])))
        self.log(T("v_ideal") % p["v_ideal"])
        if p["rate"] is None:
            self.err(T("no_fit"))
            self.plan = None
            return
        self.plan = p
        self.v_rate.set("%g" % p["rate"])
        self.log(T("selected") % (p["rate"], p["t_disc"], p["fps_target"]), "green")
        self.log(T("set_fps") % p["fps_target"], "big")
        if self.speeds.offset() is None:
            self.warn(T("not_measured"))
        self._save()

    def _real(self, direction, v):
        """Expected real speed; when not measured yet, the slowest possibility."""
        r = self.speeds.real(direction, v)
        if r is None:
            r = v - 1.0
        return max(0.3, r)

    def _duration(self, direction):
        marg = to_float(self.vars["margin"].get(), 15) / 100.0
        v = to_float(self.v_rate.get(), 1)
        eph = solar_ephemeris(julian_day_utc())
        return eph["diam"] / (SIDEREAL * self._real(direction, v) * math.cos(eph["dec"])) * (1 + 2 * marg)

    # ---------------- scanning ----------------
    def _after(self, seconds, fn):
        self.job = self.root.after(max(1, int(1000 * seconds)), fn)

    def _cancel(self):
        if self.job is not None:
            try:
                self.root.after_cancel(self.job)
            except Exception:
                pass
            self.job = None

    def start_scan(self, direction, from_sequence=False):
        if not self.mount:
            self.err(T("mount_nc"))
            return False
        v = to_float(self.v_rate.get(), 0)
        if v <= 0:
            self.err(T("bad_speed"))
            return False
        pre = max(0, int(to_float(self.vars["preroll"].get(), 3)))
        self.scan_dir = direction
        self.log(T("start_rec") % pre, "big")
        self.beep(2)
        self._after(pre, lambda: self._go(direction, v, from_sequence))
        return True

    def _go(self, direction, v, from_sequence):
        try:
            self._move_ra(direction, v)
        except Exception as ex:
            self.err(T("ascom_err") % ex)
            self.seq_total = 0
            return
        self.t_start = time.time()
        self.log(T("scan_started") % (T(direction), T("with") if direction == "RA+" else T("against"),
                                      to_float(self.v_rate.get(), 0)), "blue")
        dur = self._duration(direction)
        self.log(T("dur_info") % dur)
        self.seq_last_dur = dur
        if from_sequence:
            self.log(T("seq_item") % (self.seq_done + 1, self.seq_total, T(direction), dur))
            self._after(dur, self._seq_scan_done)
        elif self.vars["autostop"].get():
            self._after(dur, self._end_scan)

    def on_stop(self):
        self._cancel()
        if self.seq_total > 0:
            self.seq_total = 0
            self.warn(T("seq_stopped"))
        self._end_scan()

    def _end_scan(self):
        self.job = None
        if self.mount:
            self.mount.halt()
        if self.t_start is None:
            return
        wall = time.time() - self.t_start
        t0 = self.t_start
        self.t_start = None
        self.log(T("stop_rec"), "big")
        self.beep(1)
        self.log(T("scan_end") % wall)
        if self.vars["autocheck"].get() and self.vars["folder"].get():
            direction = self.scan_dir
            self.root.after(4000, lambda: self._auto_check(t0 - 30, wall, direction))

    def _auto_check(self, since, wall, direction):
        p = newest_ser(self.vars["folder"].get(), since)
        if not p:
            self.warn(T("no_ser"))
            return
        self.check_ser(p, wall, direction)

    def on_folder(self):
        d = filedialog.askdirectory(initialdir=self.vars["folder"].get() or None)
        if d:
            self.vars["folder"].set(d)
            self._save()

    def on_check_file(self):
        p = filedialog.askopenfilename(filetypes=[("SER", "*.ser")], initialdir=self.vars["folder"].get() or None)
        if p:
            self.check_ser(p, None, None)

    def check_ser(self, path, wall, direction):
        self.log(T("checking") % os.path.basename(path))
        eph = solar_ephemeris(julian_day_utc())
        info = "%s v%s P%.1f B%.1f" % (direction or "-", self.v_rate.get().strip(), eph["P"], eph["B0"])
        try:
            ser_write_text(path, self.vars["observer"].get(), self.vars["instrument"].get() + " " + info,
                           self.vars["telescope"].get())
        except Exception as ex:
            self.warn(T("ser_hdr") + str(ex))
        try:
            curve, stamps = ser_brightness_curve(path)
            tr = disc_transit(curve, stamps)
            if wall is None or tr["t_cross"] is None:      # no timestamps: use the frame rate
                wall = tr["n"] / max(1.0, to_float(self.vars["fps"].get(), 30))
            v = to_float(self.v_rate.get(), 0)
            v_cmd = self._real(direction, v) if direction and self.speeds.offset() is not None else v
            chk = check_speed(tr, wall, v_cmd, eph["diam"], eph["dec"], self._scale())
            self.log(T("disc") % (tr["i_in"], tr["i_out"], tr["n"], chk["t_cross"]))
            if not tr["complete"]:
                self.warn(T("incomplete"))
            if "v_real" in chk:
                msg = T("real_speed") % (chk["v_real"], v_cmd, chk["px_per_frame"])
                k = chk.get("factor")
                if k is not None and abs(k - 1) <= 0.1:
                    self.log(msg + "  → OK", "green")
                elif k is not None:
                    self.warn(msg + T("factor") % (k, T("squashed") if k > 1 else T("stretched")))
                else:
                    self.log(msg)
                if direction and tr["complete"] and v > 0:
                    self.speeds.learn(direction, v, chk["v_real"])
                    self.log(T("learned") % (T(direction), v, chk["v_real"]), "green")
                    self._save()
        except Exception as ex:
            self.warn(T("no_check") + str(ex))

    # ---------------- sequence ----------------
    def on_sequence(self):
        if self.plan is None:
            self.warn(T("plan_first"))
            return
        if not self.mount:
            self.err(T("mount_nc"))
            return
        if self.speeds.offset() is None:
            self.warn(T("measure_first"))
            return
        self.seq_total = max(2, int(to_float(self.v_nseq.get(), 2)))
        self.seq_done = 0
        self.seq_mode = max(0, self.cmb_mode.current())
        self.log(T("seq_start") % (self.seq_total, T("mode%d" % self.seq_mode)), "blue")
        self.log(T("seq_hint") % T(seq_direction(self.seq_mode, 0)), "blue")
        if self.seq_mode != 0:
            self.log(T("seq_return") % to_float(self.vars["ret"].get(), CFG["return_rate"]))
        self._save()
        self._seq_next()

    def _seq_next(self):
        if self.seq_total <= 0:
            return
        if self.seq_done >= self.seq_total:
            self.seq_total = 0
            self.log(T("seq_done"), "green")
            return
        self.start_scan(seq_direction(self.seq_mode, self.seq_done), from_sequence=True)

    def _seq_scan_done(self):
        self._end_scan()
        self.seq_done += 1
        if self.seq_total <= 0:
            return
        if self.seq_done >= self.seq_total:
            self.seq_total = 0
            self.log(T("seq_done"), "green")
            return
        pause = to_float(self.vars["pause"].get(), 5)
        if self.seq_mode != 0:
            v_scan = to_float(self.v_rate.get(), 1)
            v_ret = to_float(self.vars["ret"].get(), CFG["return_rate"]) or v_scan
            back = "RA-" if seq_direction(self.seq_mode, self.seq_done - 1) == "RA+" else "RA+"
            d0 = seq_direction(self.seq_mode, self.seq_done - 1)
            t_back = self.seq_last_dur * self._real(d0, v_scan) / self._real(back, v_ret)
            try:
                self._move_ra(back, v_ret)
            except Exception as ex:
                self.err(T("ascom_err") % ex)
                self.seq_total = 0
                return
            self.log(T("returning") % (T(back), v_ret, t_back))

            def after_return():
                self.mount.halt()
                self._after(pause, self._seq_next)
            self._after(t_back, after_return)
        else:
            self._after(pause, self._seq_next)

    # ---------------- shutdown ----------------
    def on_close(self):
        self._save()
        try:
            self._cancel()
            if self.mount:
                self.mount.close()
        finally:
            self.root.destroy()


def main():
    if tk is None:
        print("tkinter is required")
        return
    root = tk.Tk()
    try:
        here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        ico = os.path.join(here, "pySolex_Scan.ico")
        if os.path.exists(ico):
            root.iconbitmap(ico)
    except Exception:
        pass
    StandaloneApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
