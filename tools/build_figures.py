"""Build the course report from docs/REPORT.md and recorded experiment data.

Run in an environment with python-docx, matplotlib and Pillow installed.
Rendering/visual QA is a separate delivery step.
"""
import json
import os
from pathlib import Path
import re
import tempfile

os.environ.setdefault('MPLCONFIGDIR', str(Path(tempfile.gettempdir()) / 'faq-matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / 'docs/figures'
OUT = ROOT / 'deliverables'
STEM = 'PB24061355苏鸣谦简易购物自动问答系统'


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def figures():
    FIG.mkdir(exist_ok=True)
    config = json.loads((ROOT / 'models/faq-single-adapt-seed42/config.json').read_text())
    assert (config['num_hidden_layers'], config['num_attention_heads'], config['hidden_size']) == (4, 8, 512)
    spec = {
        'version': '1.0',
        'figure': {'title': 'Shared BGE retrieval branch', 'target': 'paper', 'direction': 'LR', 'width_mm': 160},
        'metadata': {'source_files': ['faq/neural.py', 'faq/retrieval_common.py', 'models/faq-single-adapt-seed42/config.json'],
                     'mode': 'paper-overview', 'unresolved': [],
                     'review': 'One shared encoder, 4 layers, 8 heads, 512 hidden; only standard questions indexed. Rules and training loss excluded from inference figure.'},
        'nodes': [
            {'id': 'query', 'label': 'User query', 'role': 'input', 'kind': 'data'},
            {'id': 'faq', 'label': '80 FAQ questions', 'role': 'input', 'kind': 'data'},
            {'id': 'encoder', 'label': 'Shared tokenizer and BGE', 'role': 'backbone', 'kind': 'module', 'shared': True, 'repeat': 1,
             'details': ['max length 128', '4 encoder layers', '8 attention heads', 'hidden 512, FFN 2048']},
            {'id': 'qvec', 'label': 'CLS and L2 / query vector', 'role': 'representation', 'kind': 'module', 'shape': '1 x 512'},
            {'id': 'dvec', 'label': 'CLS and L2 / FAQ vectors', 'role': 'representation', 'kind': 'module', 'shape': '80 x 512'},
            {'id': 'rank', 'label': 'Dot product and ranking', 'role': 'head', 'kind': 'operator'},
            {'id': 'policy', 'label': 'Answer / clarify / reject', 'role': 'output', 'kind': 'output'},
        ],
        'edges': [{'from': a, 'to': b, 'type': 'main'} for a, b in [('query','encoder'),('faq','encoder'),('encoder','qvec'),('encoder','dvec'),('qvec','rank'),('dvec','rank'),('rank','policy')]],
    }
    dump(FIG / 'architecture.json', spec)
    with plt.rc_context({'font.family': 'DejaVu Sans', 'font.size': 10, 'svg.fonttype': 'none', 'axes.spines.top': False, 'axes.spines.right': False}):
        fig, ax = plt.subplots(figsize=(8, 3.8))
        ax.set(xlim=(0, 10), ylim=(0, 5)); ax.axis('off')
        boxes = {
            'query': (0.15, 3.45, 1.7, .85, 'User query\nq'),
            'faq': (0.15, 1.65, 1.7, .85, '80 FAQ\nquestions'),
            'encoder': (2.35, 1.55, 2.3, 2.85, 'Shared tokenizer\nand BGE encoder\n\n4 layers · 8 heads\nhidden 512\nmax length 128'),
            'qvec': (5.2, 3.45, 2.0, .85, 'CLS + L2\n1 × 512'),
            'dvec': (5.2, 1.65, 2.0, .85, 'CLS + L2\n80 × 512 cached'),
            'rank': (7.75, 2.45, 2.1, 1.2, 'Dot product\nand ranking'),
            'policy': (7.75, .35, 2.1, 1.15, 'Score policy\nAnswer / clarify\n/ reject'),
        }
        for name, (x,y,w,h,label) in boxes.items():
            ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.025', linewidth=1, edgecolor='#344656', facecolor='#e6f0f5' if name=='encoder' else '#f7f8f9'))
            ax.text(x+w/2,y+h/2,label,ha='center',va='center',fontsize=10)
        def arrow(xy1,xy2):
            ax.annotate('',xy=xy2,xytext=xy1,arrowprops={'arrowstyle':'->','color':'#344656','lw':1.2})
        arrow((1.87,3.88),(2.33,3.88));arrow((1.87,2.08),(2.33,2.08))
        arrow((4.67,3.88),(5.18,3.88));arrow((4.67,2.08),(5.18,2.08))
        arrow((7.22,3.88),(7.73,3.4));arrow((7.22,2.08),(7.73,2.65));arrow((8.8,2.43),(8.8,1.52))
        fig.subplots_adjust(left=.01,right=.99,bottom=.01,top=.99)
        for ext in ['png','svg']:
            fig.savefig(FIG/f'architecture.{ext}',dpi=220)
        plt.close(fig)
        report=json.loads((ROOT/'outputs/final_test_report_user_supplied.json').read_text())
        results=report['results']; keys=['tfidf','base','random_seed42','hard_seed42']
        vals=[100*results[k]['metrics']['top1'] for k in keys]
        labels=['TF-IDF','Base BGE','Random seed42','Hard seed42']
        fig,ax=plt.subplots(figsize=(7,3.1),layout='constrained')
        bars=ax.barh(labels,vals,color=['#999999','#6689a1','#287d8e','#b78949'],height=.58)
        ax.invert_yaxis();ax.set_xlim(0,100);ax.set_xlabel('Top-1 accuracy (%) · frozen test, n = 80')
        ax.set_xticks([0,25,50,75,100]);ax.grid(axis='x',alpha=.2);ax.set_axisbelow(True)
        for bar,v in zip(bars,vals):ax.text(v+1.3,bar.get_y()+bar.get_height()/2,f'{v:.2f}% ({round(v*.8)}/80)',va='center',fontsize=10)
        for ext in ['png','svg']:fig.savefig(FIG/f'retrieval_results.{ext}',dpi=220)
        plt.close(fig)
        run=ROOT/'outputs/single_adapt_received_20261213/runs/single_adapt_seed42'
        history=[json.loads(x) for x in (run/'history.jsonl').read_text().splitlines()]
        baseline=json.loads((run/'baseline_metrics.json').read_text())
        epochs=[x['epoch'] for x in history]
        fig,axes=plt.subplots(1,2,figsize=(7,2.7),layout='constrained')
        axes[0].plot(epochs,[x['train_loss'] for x in history],'o-',color='#287d8e');axes[0].set(xlabel='Epoch',ylabel='Training loss',xticks=epochs,ylim=(0,.06))
        for key,label,style in [('new_validation','New dev (n=35)','o-'),('old_validation','Old val (n=80)','s--')]:
            y=[baseline[key]['metrics']['top1']]+[x['metrics'][key]['metrics']['top1'] for x in history]
            axes[1].plot([0]+epochs,[100*z for z in y],style,label=label)
        axes[1].axvline(2,ls=':',color='#777777',lw=1)
        axes[1].set(xlabel='Epoch (selected = 2)',ylabel='Top-1 (%)',xticks=[0,1,2,3],ylim=(75,100));axes[1].legend(fontsize=8,loc='lower right')
        for ax in axes:ax.grid(alpha=.18)
        for ext in ['png','svg']:fig.savefig(FIG/f'adaptation.{ext}',dpi=220)
        plt.close(fig)
        dump(FIG/'figure_data.json',{'original_test_source':'outputs/final_test_report_user_supplied.json','retrieval':{k:results[k]['metrics'] for k in keys},'adaptation_source':str(run.relative_to(ROOT)),'history':history,'baseline':baseline,'display':{'bar_axis_percent':[0,100],'line_axis_percent':[75,100],'uncertainty':'none; single seed, no independent replication'}})



if __name__ == "__main__":
    figures()
