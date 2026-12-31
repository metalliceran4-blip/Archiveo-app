"""Archiveo - nouveaux themes (palettes testees : texte/panneau >= 9:1, texte secondaire, bouton, menu >= 4,5:1).

Integration dans main.py :
    1) from themes_v16 import THEMES_NOUVEAUX, extra_css
    2) apres le dictionnaire THEMES :  THEMES.update(THEMES_NOUVEAUX)
    3) a la fin de _make_style_css(t) :  return base_css + extra_css(t)   (degrades sur fond et boutons)
Les 11 cles historiques (bg, panel, text, muted, accent, accent_text, side, side_text, border, input, quick) sont gardees ;
bg2 et accent2 sont facultatives (seconde couleur des degrades).
"""

THEMES_NOUVEAUX = {'Abricot': {'bg': '#fcf1e6',
             'bg2': '#f9dcc8',
             'panel': '#fffaf4',
             'text': '#4a3428',
             'muted': '#7d5f4c',
             'accent': '#c2513a',
             'accent2': '#d4693f',
             'accent_text': '#ffffff',
             'side': '#9a4f38',
             'side_text': '#fff5ec',
             'border': '#f0d9c4',
             'input': '#ffffff',
             'quick': '#ffd9bd'},
 'Abricot sombre': {'bg': '#2a1f1a',
                    'bg2': '#3a2a22',
                    'panel': '#34271f',
                    'text': '#f6e7da',
                    'muted': '#c7ab97',
                    'accent': '#e8955a',
                    'accent2': '#f0b98d',
                    'accent_text': '#2a1f1a',
                    'side': '#1d1511',
                    'side_text': '#f6e7da',
                    'border': '#4d3a2e',
                    'input': '#3d2d24',
                    'quick': '#f0b98d'},
 'Twilight électrique': {'bg': '#0e0f1f',
                         'bg2': '#1a1340',
                         'panel': '#171a33',
                         'text': '#eef0ff',
                         'muted': '#a5b0d8',
                         'accent': '#6366f1',
                         'accent2': '#22d3ee',
                         'accent_text': '#ffffff',
                         'side': '#07070f',
                         'side_text': '#e8ecff',
                         'border': '#2b2f55',
                         'input': '#1d2142',
                         'quick': '#67e8f9'},
 'Nuit de Tokyo': {'bg': '#1a1b26',
                   'bg2': '#24283b',
                   'panel': '#24283b',
                   'text': '#c0caf5',
                   'muted': '#868fb7',
                   'accent': '#7aa2f7',
                   'accent2': '#bb9af7',
                   'accent_text': '#1a1b26',
                   'side': '#16161e',
                   'side_text': '#a9b1d6',
                   'border': '#3b4261',
                   'input': '#1f2335',
                   'quick': '#7dcfff'},
 'Rosé des bois': {'bg': '#191724',
                   'bg2': '#26233a',
                   'panel': '#1f1d2e',
                   'text': '#e0def4',
                   'muted': '#a09cc0',
                   'accent': '#c4a7e7',
                   'accent2': '#ebbcba',
                   'accent_text': '#191724',
                   'side': '#12101c',
                   'side_text': '#e0def4',
                   'border': '#403d52',
                   'input': '#26233a',
                   'quick': '#ebbcba'},
 'Argile & olive': {'bg': '#f4ede4',
                    'bg2': '#ead9c6',
                    'panel': '#fffdf9',
                    'text': '#3a2e26',
                    'muted': '#7a6757',
                    'accent': '#b4532f',
                    'accent2': '#c9703f',
                    'accent_text': '#ffffff',
                    'side': '#4a3a2e',
                    'side_text': '#f4ede4',
                    'border': '#e4d6c6',
                    'input': '#ffffff',
                    'quick': '#cfd6a5'},
 'Minéral froid': {'bg': '#1e2a33',
                   'bg2': '#27363f',
                   'panel': '#2c3c47',
                   'text': '#e6f1f7',
                   'muted': '#9db4c2',
                   'accent': '#c97b4a',
                   'accent2': '#e39b6b',
                   'accent_text': '#1e2a33',
                   'side': '#16202a',
                   'side_text': '#cfe8f5',
                   'border': '#4a6070',
                   'input': '#25343e',
                   'quick': '#8ecae6'},
 'Sauge & mousse': {'bg': '#e3ebdf',
                    'bg2': '#c9d8c5',
                    'panel': '#f8fbf6',
                    'text': '#1f3a30',
                    'muted': '#506b5d',
                    'accent': '#2f5d50',
                    'accent2': '#4b8a74',
                    'accent_text': '#ffffff',
                    'side': '#2f5d50',
                    'side_text': '#effaf4',
                    'border': '#c5d6c0',
                    'input': '#ffffff',
                    'quick': '#b9d6b0'}}


def extra_css(t):
    """Feuille de style complementaire : degrade doux sur le fond des pages et degrade sur les boutons principaux. Aucune dependance : si bg2/accent2 manquent, rien n'est ajoute."""
    bg2, acc2 = t.get("bg2"), t.get("accent2")
    css = ""
    if bg2:
        grad = f"qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t['bg']}, stop:1 {bg2})"
        css += f"QMainWindow, QDialog, QStackedWidget, QScrollArea, #page {{ background:{grad}; }}\n"
    if acc2:
        css += f"QPushButton {{ background:qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent']}, stop:1 {acc2}); }}\n"
        css += f"QPushButton:disabled {{ background:{t['border']}; color:{t['muted']}; }}\n"
        css += f"QPushButton#secondary {{ background:{t['input']}; color:{t['text']}; }}\n"
        css += f"QProgressBar::chunk {{ background:qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent']}, stop:1 {acc2}); }}\n"
    return css
