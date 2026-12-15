"""Build the editable report from reports/report.md after build_figures.py."""
from pathlib import Path
import re
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports'
STEM = 'PB24061355苏鸣谦简易购物自动问答系统'

def set_font(style, name='Songti SC', size=10.5):
    style.font.name=name;style.font.size=Pt(size);style.font.color.rgb=RGBColor(0,0,0)
    fonts=style.element.get_or_add_rPr().get_or_add_rFonts()
    for key in list(fonts.attrib):
        if key.endswith('Theme'): del fonts.attrib[key]
    fonts.set(qn('w:eastAsia'),name)


def document(source, output):
    doc=Document();sec=doc.sections[0]
    sec.page_width=Cm(21);sec.page_height=Cm(29.7)
    sec.top_margin=Cm(1.9);sec.bottom_margin=Cm(1.8);sec.left_margin=Cm(2.2);sec.right_margin=Cm(2.2)
    for name in ['Normal','Body Text','Caption','List Paragraph']:
        set_font(doc.styles[name])
        doc.styles[name].paragraph_format.space_after=Pt(6)
        doc.styles[name].paragraph_format.line_spacing=Pt(15)
    doc.styles['Caption'].font.size=Pt(9)
    doc.styles['Caption'].font.bold=False
    doc.styles['Caption'].paragraph_format.line_spacing=Pt(12)
    for name,size in [('Title',22),('Heading 1',16),('Heading 2',12)]:
        set_font(doc.styles[name],'Heiti SC',size)
        doc.styles[name].paragraph_format.space_before=Pt(10)
        doc.styles[name].paragraph_format.space_after=Pt(8)
    doc.core_properties.author='苏鸣谦';doc.core_properties.title='简易购物自动问答系统'
    footer=sec.footer.paragraphs[0];footer.alignment=2
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
    lines=source.read_text().splitlines();i=0;first=True
    while i<len(lines):
        line=lines[i].strip();i+=1
        if not line:continue
        if line=='<!-- pagebreak -->':doc.add_page_break();continue
        if line.startswith('!['):
            path=re.search(r'\]\((.+)\)',line).group(1);doc.add_picture(str(source.parent/path),width=Cm(16.3))
            doc.paragraphs[-1].paragraph_format.line_spacing=1.0
            doc.paragraphs[-1].paragraph_format.keep_with_next=True
            continue
        if line.startswith('|'):
            rows=[line]
            while i<len(lines) and lines[i].strip().startswith('|'):
                rows.append(lines[i].strip());i+=1
            cells=[[v.strip() for v in r.strip('|').split('|')] for r in rows if not re.match(r'^\|[\s:|\-]+\|$',r)]
            table=doc.add_table(rows=1,cols=len(cells[0]));table.style='Normal Table'
            # Neutral table palette; explicit header text and repeated headings.
            table.autofit=False
            widths = [3.2,1.5,11.9] if cells[0][0]=='数据部分' else ([5.0,5.8,5.8] if len(cells[0])==3 else ([5.4,11.2] if len(cells[0])==2 else ([5.2,2.3,2.3,6.8] if len(cells[0])==4 else [5,2.9,2.9,2.9,2.9])))
            for col,width in zip(table.columns,widths): col.width=Cm(width)
            for index,row in enumerate(cells):
                dest=table.rows[0].cells if index==0 else table.add_row().cells
                for j,(cell,text) in enumerate(zip(dest,row)):
                    cell.width=Cm(widths[j])
                    cell.text=text
                    for p in cell.paragraphs:
                        p.paragraph_format.space_after=Pt(3);p.paragraph_format.space_before=Pt(3);p.paragraph_format.line_spacing=Pt(12)
                        for run in p.runs:run.font.size=Pt(9);run.bold=index==0;run.font.color.rgb=RGBColor(0,0,0)
                    if index==0:
                        pr=cell._tc.get_or_add_tcPr();shd=OxmlElement('w:shd');shd.set(qn('w:fill'),'EAEFF2');pr.append(shd)
                trPr=table.rows[index]._tr.get_or_add_trPr();trPr.append(OxmlElement('w:cantSplit'))
                if index==0:trPr.append(OxmlElement('w:tblHeader'))
            doc.add_paragraph().paragraph_format.space_after=Pt(0)
            continue
        if line.startswith('# '):
            doc.add_paragraph(line[2:],style='Title' if first else 'Heading 1');first=False
        elif line.startswith('## '):doc.add_paragraph(line[3:],style='Heading 2')
        elif line.startswith('图 ') or line.startswith('表 '):doc.add_paragraph(line,style='Caption')
        else:doc.add_paragraph(line)
    for p in doc.paragraphs:
        pr=p._p.get_or_add_pPr();snap=OxmlElement('w:snapToGrid');snap.set(qn('w:val'),'0');pr.append(snap)
    for part in [doc.styles.element, doc.element]:
        for border in list(part.iter(qn('w:pBdr'))):
            border.getparent().remove(border)
    output.parent.mkdir(exist_ok=True)
    doc.save(output)


if __name__=='__main__':
    document(ROOT/'reports/report.md',OUT/(STEM+'.docx'))
    print(OUT/(STEM+'.docx'))
