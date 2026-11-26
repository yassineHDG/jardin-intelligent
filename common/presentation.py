"""Markdown vers le sous-ensemble HTML de Telegram, avec découpage équilibré."""
import html
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit
from markdown_it import MarkdownIt

_parser = MarkdownIt('commonmark', {'html': False, 'linkify': False}).enable('table')


def escape_md(value):
    return re.sub(r'([\\`*_{}\[\]()#+.!|>~-])', r'\\\1', str(value))


def _inline(tokens):
    out=[];links=[]
    for t in tokens or []:
        if t.type=='text':out.append(html.escape(t.content,quote=False))
        elif t.type in ('softbreak','hardbreak'):out.append('\n')
        elif t.type=='code_inline':out.append('<code>'+html.escape(t.content,quote=False)+'</code>')
        elif t.type in ('strong_open','strong_close'):out.append('<b>' if t.nesting==1 else '</b>')
        elif t.type in ('em_open','em_close'):out.append('<i>' if t.nesting==1 else '</i>')
        elif t.type=='link_open':
            href=t.attrGet('href') or ''
            allowed=len(href)<1000 and urlsplit(href).scheme.lower() in ('http','https')
            links.append(allowed)
            if allowed:out.append('<a href="'+html.escape(href,quote=True)+'">')
        elif t.type=='link_close':
            if links and links.pop():out.append('</a>')
        elif t.type=='image':out.append(html.escape(t.content,quote=False))
        else:out.append(html.escape(t.content,quote=False))
    return ''.join(out)


def telegram_html(markdown):
    out = []; list_stack = []; table = False; row = []; headers = []; cell = []
    for t in _parser.parse(str(markdown)):
        if t.type == 'table_open': table = True; headers = []; continue
        if t.type == 'table_close': table = False; out.append('\n'); continue
        if table:
            if t.type == 'tr_open': row = []
            elif t.type in ('th_open', 'td_open'): cell = []
            elif t.type == 'inline': cell.append(_inline(t.children))
            elif t.type in ('th_close', 'td_close'): row.append(''.join(cell))
            elif t.type == 'tr_close':
                if not headers: headers = row
                else:
                    out.append('• '+' · '.join('<b>'+h+'</b> : '+v for h,v in zip(headers,row))+'\n')
            continue
        if t.type == 'inline': out.append(_inline(t.children))
        elif t.type in ('fence', 'code_block'): out.append('<pre>'+html.escape(t.content.rstrip(), quote=False)+'</pre>\n\n')
        elif t.type == 'heading_open': out.append('<b>')
        elif t.type == 'heading_close': out.append('</b>\n\n')
        elif t.type == 'paragraph_close': out.append('\n' if list_stack else '\n\n')
        elif t.type in ('bullet_list_open', 'ordered_list_open'): list_stack.append(int(t.attrGet('start') or 1) if t.type.startswith('ordered') else None)
        elif t.type in ('bullet_list_close', 'ordered_list_close'): list_stack.pop(); out.append('\n')
        elif t.type == 'list_item_open':
            n = list_stack[-1]
            out.append('  '*(len(list_stack)-1)+(str(n)+'. ' if n is not None else '• '))
            if n is not None: list_stack[-1] += 1
        elif t.type == 'blockquote_open': out.append('💬 ')
        elif t.type == 'hr': out.append('────────\n')
    return re.sub(r'\n{3,}', '\n\n', ''.join(out)).strip()


class _Chunks(HTMLParser):
    def __init__(self, limit):
        super().__init__(convert_charrefs=True)
        self.limit = limit; self.stack = []; self.parts = []; self.buf = ''; self.has_text = False

    def _flush(self):
        if self.has_text:
            self.parts.append(self.buf+''.join('</'+tag+'>' for tag, raw in reversed(self.stack)))
        self.buf = ''.join(raw for tag, raw in self.stack); self.has_text = False

    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        if len(self.buf)+len(raw)+sum(len(tag)+3 for tag,_ in self.stack)+40 > self.limit: self._flush()
        self.buf += raw; self.stack.append((tag,raw))

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop(); self.buf += '</'+tag+'>'

    def handle_data(self, data):
        for c in data:
            escaped = html.escape(c, quote=False)
            size = len((self.buf+escaped).encode('utf-16-le'))//2
            if size+sum(len(t)+3 for t,_ in self.stack) > self.limit: self._flush()
            self.buf += escaped; self.has_text = True


def telegram_chunks(markdown, limit=3500):
    parser = _Chunks(limit); parser.feed(telegram_html(markdown)); parser._flush()
    return parser.parts or ['…']


def plain_text(markdown):
    class Text(HTMLParser):
        def __init__(self): super().__init__(); self.text=[]
        def handle_data(self,data): self.text.append(data)
    parser=Text();parser.feed(telegram_html(markdown));return ''.join(parser.text)


def zone_label(z):
    name = z.get('name') or z['id']
    plant = re.sub(r'\s*\(exemple\)', '', z.get('plant',''), flags=re.I).strip()
    return name+' — '+plant.capitalize() if plant and plant.lower() not in name.lower() else name


def age_label(seconds):
    if seconds is None: return 'aucune mesure'
    seconds=max(0,int(seconds))
    if seconds<60:return f'il y a {seconds} secondes'
    if seconds<3600:return f'il y a {seconds//60} minutes'
    return f'il y a {seconds//3600} heures'


RUN_LABELS={'queued':'en attente du simulateur','running':'en cours','completed':'terminé',
            'interrupted':'interrompu','refused':'refusé','rejected':'refusée','expired':'expirée',
            'blocked':'bloquée','approved':'déjà validée','done':'envoyé','pending':'en attente',
            'needs_review':'à vérifier avant un nouvel envoi','retry':'nouvelle tentative prévue','waiting':'en attente'}
