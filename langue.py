"""Le loupiot, sa langue à lui : de petits bruits à la place des mots, quand les mots n'apprendraient rien (option « Parler loupiot », éteinte au départ).
Une seule règle : dans le doute, il parle. Un bruit veut donc toujours dire « c'est fait » ou « je t'ai entendu », jamais « je n'ai pas réussi ».
Ses sons sont inventés et calculés ici, dans la gamme de ses autres bruits : une petite voix, des bulles, des sifflets. Ils n'imitent aucun film."""
import random
import re
from datetime import datetime, timedelta

import numpy as np

import bruits
import glitch
import memoire
import oreille
import profil
import tournures
from humeur import FIN
from Workspace.assistant_local import normaliser

# {air : (force en décibels, son visage, ce qu'il veut dire, ses variantes)}. Mesurée pareil (bruits.ressentie), sa voix va de -27, tendre, à -16, joyeuse ; ses autres bruits sont vers -30.
# Une variante se lit syllabe par syllabe : matière, note de départ, notes d'arrivée, centièmes de seconde. v voix, m bouche fermée, b bulle, s sifflet, t trille, g grognement, c cloche. « . » un silence, « ?3 » trois syllabes au hasard.
AIRS = {
    "ecoute":   (-24, "sourire", "Oui ?", "m0>3:17|v-1:6 v1>4:15|m2>1>4:20"),
    "oui":      (-24, "sourire", "Oui.", "m0:9 m3>2:17|v1:7 v3>4:15|m1>0:8 v2>4:16"),
    "fait":     (-24, "joie", "C'est fait.", "b0:6 b2:6 v3>5:16|v0:7 v2:7 v4>5:16|b3:6 v1:7 v4>5:17"),
    "plus":     (-24, "joie", "C'est parti !", "v0>2:8 v2>4:8 v4>7:20|b-1:5 b1:5 b3:5 v4>6:19|v-1>1:9 v1>5:20 c10:30"),
    "moins":    (-25, "sourire", "Voilà, c'est coupé.", "v5>4:8 v3>2:8 v1>-2:22|b5:5 b3:5 v2>-1:21|v4>2:9 v2>-2:24"),
    "voila":    (-24, "joie", "Voilà !", "v2:7 v0:6 v4>5:20 c10:40|b2:5 b2:5 v3>6:21 c12:40|v1>2:7 . v4>5:22 c9:40"),
    "compris":  (-25, "calme", "D'accord.", "m2>1:9 m1>2:14|v1:7 v2>1:15|m0:8 m1>0:16"),
    "attend":   (-27, "calme", "Une petite seconde.", "m1>2>1:32 . ?2 m0>1:14|m0>1>0:24 .. b1:5 .. b1:5 .. b1:5|m2>1:16 ?2 m1>2>1:28"),
    "derien":   (-25, "tendre", "Avec plaisir.", "v4>5:9 ?3 v3>2:9 v1>0:28|m2>4:12 ?3 v4>1:32|v3:8 v4>3:9 ?2 v2>0:28"),
    "fier":     (-24, "joie", "Oh, merci !", "v0:6 v2:6 v4:6 t5>7:28 . ?3 v5>7>6:26 c12:40|v2>4:9 v4>5:8 v5>7>6:24 . ?3 v4>5:16 c10:40|v3>5:8 v2>4:8 ?3 t4>6:26 v5>7:14"),
    "content":  (-24, "joie", "Tant mieux !", "v2>4:9 ?3 v4>5:18|m1>3:12 ?2 v3>5:19|v1>2:8 v3>4:8 ?2 v4>6>5:22"),
    "salut":    (-24, "joie", "Salut !", "v0>3:12 v2>5:21 . ?3 v3>4:14|v1>4:11 . v1>5>4:25 ?2 b5:6|b0:5 v1>4:10 v3>5>3:26 . ?3 v2>4:15"),
    "nuit":     (-27, "tendre", "Bonne nuit.", "v-1>2:24 v2>3>-2:66|m2>1:20 m1>0:20 v0>-2:48|m1>2:18 v2>1>-3:62"),
    "aplus":    (-25, "sourire", "À tout à l'heure.", "v3>4:8 v2:7 ?3 v3>1:27|v4>2:10 v2>4:10 ?2 v3>0:27|m2:7 ?3 v4>3:9 v2>0:28"),
    "rire":     (-24, "joie", "Hi hi !", "v5:6 v4:5 v5:6 v3:5 v4:6 v2>0:11 .. v5:5 v4:5 v3>1:10|v3>6:9 v5:5 v4:5 v5:5 v3:5 v4:5 v2:8 . b5:5 b3:5|b5:4 v6>4:7 b4:4 v5>3:7 b3:4 v4>1:12 . v3>6:12"),
    "innocent": (-25, "innocent", "Moi ? Je n'ai rien fait.", "v0>4:14 ... s2>4:20 . s4>3:11 s3>2:11 s2>1>3:38|m1>3:13 ... s3:12 s5:12 s4:12 . s2>3>1:36|v2>5:12 ... s1>3:16 s3>2:13 .. s2>4:16 s4>1:28"),
    "surprise": (-24, "surprise", "Oh ! Ça alors.", "v-1>5:17 . v4>6:11 ?3 v3>5:16|v0>6>5:27 .. ?3 v4>5:14|b1>5:6 v2>6:19 . ?2 t5>4:22"),
    "doute":    (-25, "calme", "Va savoir.", "m0:12 m-2:12 m1>0:21|v1>0:11 m-1:11 m1>2>0:27|?2 m1:11 m-1:11 m0>1>-1:26"),
    "boude":    (-26, "boude", "Pff, dis donc.", "g-3>-2:15 g-3>-5:27 .. b0:5 b-2:6|g-4>-3:12 . ?2 g-2>-5:30|v1>0:8 g-3>-5:30 . m0>-2:14"),
    "cestrien": (-25, "tendre", "Ce n'est rien.", "m2:8 v1:8 ?2 v2>0:23|v2>3:9 ?2 m1>0:25|m1>2:10 ?2 v2>0:26"),
    "youpi":    (-23, "joie", "Youpi !", "v0>2:7 v2>4:7 v4>6:8 t5>7:26 v6>8:13 c12:40|v0>3:8 v1>4:8 v2>5:8 v5>7>8:26 . ?3 v5>8:14 c13:40|v0>5:14 v0>5:14 ?3 t5>7:24 v5>7:15 c12:40"),
    "oh":       (-25, "souci", "Oh, mince.", "v2>1>-1:42 . m1>-1:18|v1:13 v-1>-2:34|v3>2:12 ?2 v1>-2:38"),
    "courage":  (-24, "joie", "Allez, tu vas y arriver !", "v0:7 v0:6 v2:7 v4>6:23 . ?2 v4>7:17|b0:5 b1:5 b2:5 b3:5 v4>7:23 . v5>7:13|v0>1:8 v1>3:8 ?2 v3>6:24"),
    "tendre":   (-26, "tendre", "Je suis bien, avec toi.", "m1>3:14 ?2 v3>2>0:44|m0>2>1:22 ?2 m1>0:30|m2>3:14 ?3 m2>1>0:38"),
}


class Dit(str):
    """Une phrase dont on sait déjà comment la dire : `air`, son petit bruit, ou "" quand il faut des mots."""
    def __new__(cls, texte, air=""):
        dit = super().__new__(cls, texte)
        dit.air = air
        return dit


def active():
    return memoire.reglage("loupiot") == "oui"


# --- Ce que l'utilisateur dit sans rien attendre : un merci, une remarque, une question rhétorique

_T = r"(?:t'es|tes|tu es)"
_TRES = r"(?:(?:vraiment|trop|tellement|super|tres|un peu|bien|si) )*"
_AVANT = r"(?:(?:ah|oh|eh|he|hey|ben|bah|bon|mais|non mais|nan mais|et|alors|franchement|allez|dis donc|dis|punaise|putain|ok|okay|d'accord|oui|ouais|euh|hum|la|tiens|super|parfait|genial|nickel|cool|top|merci) )*"
_APRES = r"(?: (?:hein|quand meme|la|toi|franchement|serieux|alors|dis donc|donc|non|ca|maintenant|aussi|mon (?:grand|petit|pote|vieux|ami|coeur|chou|loup)|ma (?:belle|grande|petite|puce|cherie|louve)))*"
REMARQUES = [(air, mots, re.compile(rf"{_AVANT}(?:{motif}){_APRES}")) for air, mots, motif in (
    ("compris", None, r"non merci|non rien|rien|laisse(?: tomber)?|peu importe|tant pis"),
    ("derien", None, r"merci(?: (?:beaucoup|bien|infiniment|mille fois|a toi|d'avance|pour (?:tout|ca|ton aide)))*|mille mercis?|je te remercie(?: beaucoup)?|c'est (?:tres |trop |super )?gentil(?: a toi| de ta part)?|trop gentil(?:le)?"),
    ("fier", None, rf"bravo|bien (?:joue|vu|ouej)|chapeau|felicitations|gg|(?:bon|beau|super) (?:travail|boulot)|tu (?:geres|assures|dechires)|{_T} (?:la |le )?{_TRES}(?:meilleure?|forte?|geniale?|cool|top|au top|adorable|mignonne?|parfaite?|incroyable|super|belle|beau|jolie?|intelligente?|championne?|un amour|gentille?|rapide|efficace)"
                   rf"|(?:qu'est ce que je ferais|je ferais quoi|comment je ferais|que ferais je) sans toi|heureusement que {_T} la|(?:c'est qui|qui c'est)(?: qui est)? (?:le |la )(?:meilleure?|boss|patronn?e?|chef|plus (?:forte?|belle|beau|mignonne?))"),
    ("tendre", None, rf"je t'(?:aime|adore)(?: (?:bien|beaucoup|trop))?|tu m'aimes(?: bien)?|tu m'(?:as|avais) manquee?|je t'ai manque|(?:comment )?ca va(?: (?:bien|mieux))?|comment (?:tu vas|vas tu)|tu vas bien|{_T} contente?|la forme|{_T} en forme"),
    ("tendre", "Repose-toi un peu.", rf"je suis {_TRES}(?:fatiguee?|crevee?|claquee?|epuisee?)|j'ai (?:trop )?sommeil"),
    ("salut", None, r"(?:re ?)?(?:bonjour|salut|coucou|hello|bonsoir|yo|wesh|hey)(?: tout le monde)?|c'est moi|me (?:re)?voila|je suis (?:la|rentree?|revenue?|de retour)"),
    ("nuit", None, r"(?:bonne|douce) nuit|je vais (?:dormir|me coucher|au lit|au dodo)|dors bien|fais de beaux reves"),
    ("aplus", None, r"a (?:demain|plus(?: tard)?|bientot|tout a l'heure|tout de suite|la prochaine)|bonne (?:soiree|journee|apres midi)|j'y vais|je (?:te laisse|file|m'en vais|reviens)(?: (?:tout de suite|vite|dans (?:une|deux|cinq|dix|\d+) minutes?))?|je vais (?:manger|jouer|travailler|bosser)"),
    ("rire", None, rf"(?:(?:ha|ah|hi|he|eh|hu) ?){{2,}}h?|(?:mdr|lol|x?ptdr)+|(?:je suis )?mort de rire|(?:(?:c'est|{_T}) )?{_TRES}(?:drole|marrante?|rigolote?)|tu me fais (?:trop |bien )?(?:rire|marrer|rigoler)|bonne blague|elle est bonne(?: celle)?"),
    ("innocent", None, rf"{_T} serieuse?|(?:c'est )?serieux|serieusement|tu (?:te (?:fous|fiches|moques|payes|paies) de moi|me prends pour qui|plaisantes|rigoles|deconnes|blagues|me cherches|me fais marcher|(?:le fais|l'as fait) expres)|c'est (?:une |ta )?(?:blague|plaisanterie)"
                       r"|qu'est ce que tu (?:racontes|fabriques|me chantes|me fais|fous)|tu (?:racontes|fabriques|fous) quoi|c'est toi qui as? fait|a quoi tu joues|c'est quoi (?:ce|cette) (?:delire|bordel|bazar|histoire|blague|cirque)|n'importe quoi"),
    ("surprise", None, r"ah (?:bon|oui)|vraiment|c'est (?:vrai|pas vrai|pas possible|dingue|fou|ouf|incroyable|enorme|un truc de (?:fou|dingue|malade|ouf))|pas possible|sans (?:blague|deconner)|o?h? ?la la|o+u?a+h+|wa+o+u*h*|wow|la vache|(?:t'as|tu as) (?:vu|entendu)(?: ca| ce truc)?|tu te rends compte|tu y crois"
                       r"|(?:j'y|je n'y) crois pas|qui (?:l'eut|l'aurait|aurait) (?:cru|pense|dit)|comment c'est possible|on aura tout vu|incroyable|impressionnant"),
    ("oui", None, rf"n'est ce pas|pas vrai|tu (?:ne )?(?:trouves|crois|penses) pas|(?:tu es |t'es |tes |on est )d'accord(?: avec moi)?|j'ai (?:pas )?raison|elle est pas belle la vie|je suis pas (?:trop )?(?:forte?|beau|belle|genial\w*|doue\w*)|ok|okay|d'accord|entendu|compris|je vois|ca (?:marche|roule)|tres bien|tout bon|bien recu|oui|ouais|je te l'avais (?:bien )?dit|je le savais|j'en etais sure?"),
    ("content", None, rf"super|genial|parfait|nickel(?: chrome)?|impec(?:cable)?|excellent|top|cool|magnifique|{_TRES}(?:bien|beau|cool|fort)|pas mal(?: du tout)?|c'est (?:pas mal|{_TRES}(?:bien|beau|genial|parfait|nickel|top|cool|bon|super|joli|propre|chouette)|(?:exactement )?ca)|j'(?:aime|adore)(?: (?:bien|beaucoup|trop))*|ca me (?:va|plait)|ca fait plaisir|exactement|on est bien|j'(?:aime|adore)(?: (?:trop|bien|beaucoup))? (?:ce|cette|cet) \w+|quelle (?:belle|bonne|super) (?:soiree|journee|partie|musique|chanson|ambiance)"
                    rf"|(?:il|elle|ils|elles|(?:ce|cette|cet|ces) \w+) (?:est|sont) {_TRES}(?:genial\w*|beau|belle?s?|beaux|magnifiques?|super|top|cool|excellent\w*|incroyables?|mignon\w*|drole?s?)"),
    ("doute", None, r"pourquoi (?:toujours )?moi|pourquoi (?:ca tombe|c'est) (?:toujours )?(?:sur )?moi|pourquoi tant de haine|et (?:alors|puis quoi encore)|quoi encore|qu'est ce qu'on (?:va|peut) y faire|qu'est ce que (?:j'y peux|tu veux que j'y fasse)|ou va le monde|qu'est ce qui m'a pris|qui sait|(?:va|allez) savoir|c'est la vie|comment j'ai (?:pu|fait pour) (?:rater|perdre|louper|faire) ca|comment j'ai (?:pu|fait pour) (?:rater|perdre|mourir)|qui s'en (?:soucie|fiche|fout)"),
    ("boude", None, rf"{_T} {_TRES}(?:nulle?|bete|conn?e?|stupide|debile|lente?|chiante?|penible|relou|lourde?|insupportable|mechante?|un boulet|une? idiote?)|tu (?:sers a rien|comprends rien|m'enerves|me (?:saoules|soules|fatigues|gonfles|gaves))"),
    ("cestrien", None, r"(?:je suis )?desolee?|excuse(?:z)? moi|je m'excuse|oups|(?:c'est )?pas grave|c'est rien"),
    ("youpi", None, rf"(?:j'ai|on a) (?:enfin |bien |encore )?(?:gagne|reussi)|youpi|yes+|victoire|hourra|{_TRES}(?:content\w*|heureu\w+)|je suis {_TRES}(?:content\w*|heureu\w+|fiere?)|(?:je|on) (?:l'ai|les ai|l'a|les a) (?:eu|battu|defonce)s?|c'est gagne|top 1|(?:j'ai|on a) (?:enfin |encore )?(?:battu|tue|vaincu|bute) (?:le|la|les|ce|cette|mon|ma|un|une|son|leur) (?:\w+ )?(?:boss|dragons?|monstres?|ennemis?|mecs?|types?|joueurs?|equipe|adversaires?|record|score|roi|reine|chef)"),
    ("oh", None, rf"(?:j'ai|on a) (?:encore )?(?:perdu|rate|foire|loupe)|je suis mort\w*|(?:je me suis|ils m'ont|il m'a) (?:encore )?(?:fait )?(?:tuer?|tue|eu)|mince|zut|merde|c'est {_TRES}(?:nul|pas juste|abuse|chiant|relou|dommage|rageant|la (?:galere|poisse|loose))|quelle (?:galere|poisse|loose)|pas de (?:chance|bol)|dommage"),
    ("courage", None, r"souhaite moi (?:bonne )?(?:chance|courage)|croise les doigts|c'est (?:re)?parti|on y (?:re)?(?:va|tourne)|allez|go|je me lance|j'y retourne|(?:je vais|on va) (?:gagner|y arriver|reussir)|on va les (?:avoir|eclater|defoncer|battre)|tu crois que (?:je vais|on va) (?:y arriver|gagner|reussir)"))]


def remarque(ordre):
    """Son petit bruit et ce qu'il veut dire, si cette phrase n'attend pas de vraie réponse. Sinon None : ce qui n'est pas dans la liste revient au cerveau."""
    dit = tournures.nettoyer(oreille.retirer_nom(str(ordre)))[0]
    return next((Dit(mots or AIRS[air][2], air) for air, mots, motif in REMARQUES if motif.fullmatch(dit)), None) if 0 < len(dit.split()) <= 10 else None


# --- Ce que le programme répond : un geste réussi se voit ou s'entend, le reste se dit

_QUOI = r"[^:«»?]{2,70}"
CONFIRME = [(air, re.compile(motif)) for air, motif in (
    ("ecoute", r"oui(?:, dis moi)? \?"),
    ("oui", r"oui, je suis la|je t'entends de nouveau"),
    ("salut", r"systemes en ligne|bonjour \w+"),
    ("aplus", r"mise en veille des systemes|a bientot \w+|je reviens tout de suite"),
    ("attend", r"une petite seconde|je te prepare ca|je regarde(?: tes mails)?|je verifie sur les sites officiels|je lis les nouvelles"),
    ("voila", rf"voila (?:ce que je trouve sur .+|(?:tes comptes|ton bureau|l'etat de ton pc|tout ce que tu peux me dire))|voila, cote a cote|choisis (?:dans la liste|ton micro) ?{_QUOI}|choisis dans la liste|on y va, etape par etape|voila (?!ce|pourquoi|comment)[\w.'-]+(?: [\w.'-]+){{0,3}}"),
    ("plus", rf"lumieres? allumees?|j'ai monte le son|je monte le son de la tele|la tele (?:s'allume|reprend)|son de la tele remis|(?:je lance|j'ouvre) {_QUOI}|{_QUOI} s'ouvre sur la tele|{_QUOI} est au premier plan|c'est (?:lance|parti)|tes fenetres sont revenues"),
    ("moins", r"lumieres? eteintes?|j'ai baisse le son|je baisse le son de la tele|j'eteins la tele|son de la tele coupe|son coupe ou remis|tele en pause|c'est en pause|c'est ferme|j'ai ferme l'onglet|minuteur arrete|session verrouillee"),
    ("compris", r"d'accord(?:, (?:plus tard|dix minutes de plus|on laisse|on verra [^:«»?]{2,40}|plus de nouvelles le matin|je (?:n'envoie rien|garde tout|le garde|ne l'ajoute pas|n'y touche pas|reprends|ne change rien|ne filme rien|n'execute rien|ne supprime rien|reste sur l'ecran principal|te lirai les titres le matin|bouge sans bruit)))?|c'est compris|je m'arrete|c'est annule, le pc reste allume"),
    ("fait", rf"c'est (?:fait|efface)(?:, je pense avec \w+)?|couleur des lumieres changee|lumieres (?:en|a) {_QUOI}|(?:son|luminosite|tele) a \d+(?: pour cent)?|message envoye a {_QUOI}|je l'ai remis comme avant|c'est bon, j'ai repris la carte|{_QUOI} est sur l'ecran (?:de (?:gauche|droite)|du (?:milieu|haut|bas))|tache terminee|je te suis d'un ecran a l'autre|voila, tu m'entends bouger|vingt cinq minutes, c'est parti|je ne te derange plus"))]
ENTIERES = [("plus", re.compile(r"c'est (?:lance|parti) : .+|j'ai lance .+ si ce n'est pas ca, redis le moi autrement"))]  # un titre peut contenir des points
EXPLIQUE = re.compile(r"c'est (?:pris|garde|arrete)\. .+|c'est fait(?:, ta carte recupere \d+ gigas?)?\. je la reprends .+|j'ouvre .+ : c'est lui qui lance .+")  # la première fois avec des mots, ensuite il le sait


def _plat(phrase):
    return " ".join(normaliser(phrase).replace("-", " ").split()).rstrip(" .!…")


def air(texte):
    """Le petit bruit qui remplace cette réponse, ou "" s'il faut des mots. Le programme écrit ces phrases ; celles du cerveau passent par `juger`."""
    if not active() or not texte:
        return ""
    if isinstance(texte, Dit):
        return texte.air
    entier = _plat(texte)
    if trouve := next((nom for nom, motif in ENTIERES if motif.fullmatch(entier)), ""):
        return trouve
    if EXPLIQUE.fullmatch(entier):
        avant = (datetime.now() - timedelta(seconds=5)).isoformat()  # celle-ci vient peut-être d'être notée
        return "fait" if memoire.executer("SELECT count(*) FROM echanges WHERE texte=? AND moment<?", texte, avant)[0][0] else ""
    airs = [next((nom for nom, motif in CONFIRME if motif.fullmatch(_plat(phrase))), "") for phrase in FIN.split(texte.strip())]
    return airs[-1] if all(airs) else ""


# --- Ce que le cerveau répond

INTERROGE = re.compile(r"(?:(?:et|mais|alors|dis|bon|euh|ok) )*(?:verifie|cherche|trouve|quel\w*|combien|est ce|puis je|peut on|ai je|a (?:quel|combien|partir)|comment|pourquoi|qui|ou|quand|que|quoi|c'est (?:quoi|qui|ou|quand|combien)|qu'est ce|dis(?: le)? moi|donne|explique|raconte|montre|lis|resume|traduis|ecris|aide|conseille|compare|rappelle|(?:est ce que )?tu (?:peux|pourrais|sais|connais|as)|peux tu|j'ai besoin|je (?:veux|voudrais|cherche|sais pas|ne sais pas|comprends pas|n'arrive))\b")
DEDANS = re.compile(r"\b(?:quel\w*|combien|comment|pourquoi|quand|c'est (?:quoi|qui|ou)|qu'est ce|est ce (?:que |qu'?)(?!tu (?:peux|pourrais|veux))|(?:dis|donne|explique|raconte|rappelle)(?: le| les)? moi|explique|raconte|qui (?:est|a|sont|etait)|ou (?:est|sont|se)|tu sais|sais tu)\b")  # « allume la lumière et dis-moi la capitale du Pérou »
# Il raconte une bonne nouvelle, sans rien demander. L'humeur « joie » vient du cerveau : sur 40 phrases (Bancs/joie.py), il ne la donne jamais à tort à un souci.
RACONTE = re.compile(r"(?:(?:ah|oh|et|mais|bon|enfin|franchement|wow|trop bien|super|genial) )*(?:j'(?:ai|adore|aime)|je (?:suis|me|kiffe|pars|viens|vais)|on (?:a|est|fait|forme|les|l')|ils?|elles?|ce|cet|cette|ces|c'est|c'etait|mon|ma|mes|le|la|les|notre|nos)\b")
RECLAME = re.compile(r"\b(?:je (?:dois|veux|voudrais|cherche|sais)|j'aimerais|il? ?faut|besoin|aide\w*|conseil\w*|idees?|quoi|ou$|lequel|laquelle|rappel\w*|note)\b")
UTILE = re.compile(r"[?«]|\d|\b(?:ne|n'\w*|pas|plus|mais|attention|sauf|sinon|d'abord|si|impossible|desolee?|erreur|malheureusement)\b")


def interroge(ordre):
    """Il attend une vraie réponse : là, jamais de petit bruit."""
    dit = tournures.nettoyer(ordre)[0]
    return bool(INTERROGE.match(dit) or DEDANS.search(dit))


def juger(reponse, faites, avis, ordre):
    """La réponse du cerveau, suivie de ce que le programme a vraiment fait. Ses mots s'effacent devant un geste réussi ou une joie partagée, si rien d'autre n'était demandé et s'ils n'apprennent rien."""
    texte, airs, dit = " ".join(filter(None, [reponse, *faites])), [air(fait) for fait in faites], tournures.nettoyer(ordre)[0]
    if not active():
        return texte
    if avis.get("gravite") or avis.get("humeur") == "serieux" or DEDANS.search(dit):
        return Dit(texte)
    if faites:
        return Dit(texte, airs[-1] if all(airs) and not UTILE.search(_plat(reponse)) else "")
    # shortcut: pour ce PC seulement ; en ligne, un autre cerveau répond, et il n'est pas mesuré
    if avis.get("humeur") == "joie" and not (avis.get("actions") or avis.get("en_ligne")) and RACONTE.match(dit) and not RECLAME.search(dit):
        phrases = " ".join(p for p in FIN.split(reponse.strip()) if not p.endswith("?"))  # une question qu'il n'entendra pas n'attend pas de réponse
        if not UTILE.search(_plat(phrases)):
            return Dit(phrases or AIRS["youpi"][2], "youpi")
    return Dit(texte)


# --- L'option

_BRUITS = r"(?:(?:des|tes|de|les|par des|avec des|en) )*(?:petits? )?(?:bruits?|bruitages?|sons?|bips?(?: bips?)?)(?: mignons?)?"
_COMME = r"r ?2 ?d ?2|r2 ?d2|un (?:petit )?(?:robot|droide)"
OUI = re.compile(rf"(?:parle|reponds?|cause|exprime toi)[rsz]?(?: moi)?(?: (?:juste|seulement|plutot|que))?(?: avec| par)? {_BRUITS}(?: (?:au lieu|a la place) (?:de (?:parler|repondre)|des mots))?|(?:fais|faire)(?: moi)? (?:(?:juste|seulement|plutot|que) )?{_BRUITS} (?:au lieu|a la place) (?:de (?:parler|repondre)|des mots)"
                 rf"|(?:parle|fais|reponds|sois)[rsz]?(?: moi)? comme (?:{_COMME})|(?:(?:active|allume|lance|mets(?: toi)?|passe)[rsz]? )?(?:(?:en |le )*mode )(?:loupiot\w*|petits bruits|bips?(?: bips?)?|{_COMME})"
                 r"|(?:tu )?parle[rsz]?(?: moi)? (?:moins|(?:seulement |que |uniquement )*(?:quand|si) (?:c'est |il )?(?:vraiment )?(?:necessaire|utile|important|le faut|faut))|(?:ne )?parle (?:que|seulement) (?:quand|si) (?:c'est |il )?(?:vraiment )?(?:necessaire|utile|important|le faut|faut)"
                 r"|tu parles (?:beaucoup )?trop|arrete de parler (?:pour rien|tout le temps|autant)")
REVIENS = r"(?:re(?:viens?|venir|deviens?|devenir)|remets? toi|sois)"
NORMAL = rf"{REVIENS}(?: (?:a la|en(?: mode)?))? normale?"
NON = re.compile(NORMAL + r"|(?:re)?parle[rsz]?(?: moi)?(?: (?:avec des (?:vrais )?mots|normalement|comme avant|pour de vrai|vraiment))|remets? (?:les|tes) mots|(?:arrete|enleve|coupe|quitte|desactive|stop|sors)[rsz]?(?: de parler| du)?(?: en| le| ton| de)?(?: mode)? (?:loupiot\w*|petits bruits)|(?:ne )?parle plus (?:en )?loupiot\w*")
TRADUIS = re.compile(r"(?:tu (?:as |a )?di[ts] quoi|t'as dit quoi|c'est (?:de|du|dit) quoi|qu'est ce que tu (?:as dit|dis|racontes la|veux dire)|tu veux dire quoi|(?:et )?(?:ca|c'est|qu'est ce que ca) veut dire(?: quoi)?|ca veut dire quoi|tradui(?:s|t|re)(?: moi)?(?: ca)?|(?:dis|redis)(?: le)?(?: moi)?(?: ca)? (?:avec des mots|en francais)|en francais|avec des mots|c'est a dire)")


def demande(ordre):
    """Vrai s'il veut qu'on parle loupiot, faux s'il veut des mots, None si ce n'est pas la question."""
    phrases = tournures.nettoyer(ordre)
    if any(NON.fullmatch(p) for p in phrases):
        return False
    if phrases[0] == "parle" and normaliser(profil.assistant()) == "loupiot":  # « Parle loupiot » : l'oreille y a reconnu son nom, et l'a retiré
        return True
    if any(OUI.fullmatch(p) or oreille.sonne_comme(p, "parle loupiot", "parle le loupiot", "parle en loupiot", "parle-moi loupiot", "réponds en loupiot") for p in phrases):
        return True
    return None


# --- Sa voix à lui

SYLLABE = re.compile(r"([vmbstgc])(-?\d+)(?:>(-?\d+))?(?:>(-?\d+))?:(\d+)")
FORCES = {"v": 1.0, "m": 1.05, "s": .8, "t": .6, "g": 1.0, "c": .2, "b": .85}
_dernieres = {}  # {air: sa dernière variante} : jamais deux fois la même de suite


def note(degre):
    """La gamme de ses autres bruits : ré, mi, fa dièse, la, si. 0 est le ré du milieu de sa voix."""
    return bruits.RE5 * 2 ** (degre // 5) * (1, 1.12246, 1.25992, 1.49831, 1.68179)[degre % 5]


def _babil(combien, ici, hasard):
    """Des syllabes au hasard, qui se promènent autour de la dernière note : c'est ce qui le fait parler."""
    for _ in range(combien):
        matiere, ici = hasard.choice("vvvbbm"), max(-2, min(7, ici + hasard.choice((-4, -3, -2, -1, 1, 2, 3, 4))))
        yield matiere, [ici] if matiere == "b" and hasard.random() < .5 else [ici, ici + hasard.choice((-2, -1, 1, 2))], hasard.choice((.05, .06, .07, .09))
        if hasard.random() < .18:
            yield None, [ici], .05


def _lire(variante, hasard):
    """(matière, notes, secondes) pour chaque syllabe ; sans matière, un silence."""
    ici = 2
    for morceau in variante.split():
        if morceau[0] == ".":
            yield None, [ici], .045 * len(morceau)
        elif morceau[0] == "?":
            for matiere, notes, duree in _babil(int(morceau[1:]) + hasard.choice((-1, 0, 0, 1)), ici, hasard):
                ici = notes[-1]
                yield matiere, notes, duree
        else:
            m = SYLLABE.fullmatch(morceau)
            notes = [int(n) for n in m.groups()[1:4] if n]
            ici = notes[-1]
            yield m[1], notes, int(m[5]) / 100


def _syllabe(matiere, notes, duree, hasard):
    f = [note(n) * 2 ** (hasard.uniform(-14, 14) / 1200) for n in notes]
    points = [(0, f[0]), *((duree * q, n) for q, n in zip(np.linspace(.12, .72, len(f)) if len(f) > 1 else (0,), f))]
    if matiere == "v":
        return bruits.chante(points, duree, ((0, 380), (duree * .45, hasard.uniform(700, 860)), (duree, 470)), min(.06, duree / 5), .014 if duree > .24 else 0)
    if matiere == "m":
        return bruits.chante(points, duree, ((0, 330), (duree * .5, 400), (duree, 340)), min(.06, duree / 5), .012 if duree > .24 else 0, .008)
    if matiere == "b":
        return bruits.goutte(f[0] * .82, f[-1] * 1.02, duree, bruits.rebond, duree / 3.2)
    if matiere == "c":
        return bruits.cloche(f[0], duree / 5)
    return bruits.siffle(points, duree) if matiere == "s" else bruits.grogne(points, duree) if matiere == "g" else bruits.trille(f[0], f[-1], duree)


def composer(air, graine=None):
    """(son stéréo, secondes, humeur) : une variante de cet air, chantée un peu autrement à chaque fois."""
    force, ton, _, variantes = AIRS[air]
    hasard, couches, quand = random.Random(graine), [], 0.0
    variante = _dernieres[air] = hasard.choice([v for v in variantes.split("|") if v != _dernieres.get(air)])
    allure = hasard.uniform(.92, 1.1)
    for matiere, notes, duree in _lire(variante, hasard):
        duree *= allure * hasard.uniform(.93, 1.07)
        if matiere:
            couches.append((quand, FORCES[matiere] * hasard.uniform(.88, 1.05), hasard.uniform(-.22, .22), _syllabe(matiere, notes, duree, hasard)))
            if matiere in "vm" and duree > .2:  # une seconde voix, tout bas : la tendresse des longues syllabes
                couches.append((quand + .012, .16, -.3, _syllabe(matiere, [n - 2 for n in notes], duree, hasard)))
        quand += duree * (.35 if matiere == "c" else .93)
    fin = max(q + len(son) / bruits.CADENCE for q, _, _, son in couches)
    return bruits.finir(bruits.salle(bruits.melanger(*couches), .13, .26), force), fin, ton


def chanter(bande, air):
    """Cet air, posé sur la bande à la place de sa voix."""
    son, secondes, ton = composer(air)
    bande.son(glitch.bruit(son, bruits.CADENCE) if glitch.actif() else son, bruits.CADENCE, ton, secondes)
