"""Publication figures from copied verified tables. No fresh inference/statistics."""
from pathlib import Path
import os,csv,json
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/figure_rebuild'
import shutil
for sub in ['figures','tables','evidence','rendered']:(OUT/sub).mkdir(parents=True,exist_ok=True)
for p in (ROOT/'tables').glob('*.csv'):shutil.copyfile(p,OUT/'tables'/p.name)
os.environ.setdefault('MPLCONFIGDIR',str(OUT/'rendered/matplotlib_cache'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.titlesize':12,
 'axes.labelsize':10,'xtick.labelsize':10,'ytick.labelsize':11,'pdf.fonttype':42,
 'ps.fonttype':42,'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False,
 'savefig.facecolor':'white','figure.facecolor':'white'})
MODELS=['carbon','neon','qwen8','qwen32','gptoss','astra']
LABELS=['Carbon\n(incomplete)','Neon','Qwen3-8B\nthinking','Qwen3-32B\nthinking',
        'GPT-OSS-120B\nCoreWeave','Astra\n(exploratory subset)']
SHORT=['Carbon*','Neon','Qwen3-8B','Qwen3-32B','GPT-OSS','Astra†']
COLORS=['#0072B2','#009E73','#E69F00','#CC79A7','#56B4E9','#6E6E6E']
CM=LinearSegmentedColormap.from_list('blue',['#f5f8fb','#b8d8e8','#0072B2','#12304A'])
CAPTIONS={}
def read(n):return list(csv.DictReader((OUT/'tables'/n).open()))
def select(rows,**kw):
 r=[r for r in rows if all(r.get(k)==v for k,v in kw.items())];assert len(r)==1,(kw,len(r));return r[0]
def savefig(fig,name,data,caption):
 for ext in ['png','pdf','svg']:fig.savefig(OUT/'figures'/f'{name}.{ext}',dpi=300,bbox_inches='tight',pad_inches=.1)
 if data:
  keys=list(dict.fromkeys(k for r in data for k in r))
  with (OUT/'tables'/f'figure_{name}.csv').open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(data)
 CAPTIONS[name]=caption;plt.close(fig)
def heat(ax,rs,metric,title,fieldnum=None,fieldden=None):
 vals=np.zeros((6,4));selected=[]
 for i,m in enumerate(MODELS):
  for j,c in enumerate('ABCD'):
   r=select(rs,model=m,condition=c,context='all',**({'metric':metric} if metric else {}));selected.append(r)
   n=int(r[fieldnum or 'numerator']);d=int(r[fieldden or 'denominator']);vals[i,j]=100*n/d
   ax.text(j,i,f'{n}/{d}\n{100*n/d:.1f}%',ha='center',va='center',fontsize=11,
           color='white' if vals[i,j]>50 else '#14283E',linespacing=1.4)
 im=ax.imshow(vals,cmap=CM,vmin=0,vmax=100,aspect='auto')
 ax.set_xticks(range(4),list('ABCD'));ax.xaxis.tick_top();ax.set_yticks(range(6),LABELS)
 ax.tick_params(length=0,pad=6);ax.set_title(title,pad=25,loc='left')
 ax.axhline(4.5,color='#333333',lw=1,ls='--')
 for sp in ax.spines.values():sp.set_visible(False)
 return im,selected

completion=read('main__completion_and_outcomes.csv');rates=read('main__rates_and_intervals.csv')
cond=read('main__condition_contrasts.csv');context=read('main__context_contrasts.csv')

# 1. Counts, including missingness. Astra has its own scheduled denominator.
rows=[select(completion,model=m,condition='all',context='all') for m in MODELS]
fig,ax=plt.subplots(figsize=(8.2,3.5));fig.subplots_adjust(left=.23,right=.98,bottom=.18,top=.90)
for i,r in enumerate(rows):
 n=int(r['completed']);d=int(r['scheduled'])
 ax.barh(i,n,color=COLORS[i],height=.65)
 ax.barh(i,d-n,left=n,color='#eeeeee',edgecolor='#888888',hatch='////',height=.65)
 ax.text(n/2,i,f'{n}/{d}',color='white' if i!=2 else '#162536',va='center',ha='center',weight='bold')
 if d>n:ax.text(n+(d-n)/2,i,str(d-n)+' missing',ha='center',va='center',fontsize=8)
ax.set_yticks(range(6),LABELS);ax.invert_yaxis();ax.set_xlim(0,810);ax.set_xticks([0,192,384,576,768]);ax.set_xlabel('Workflow positions (counts)')
ax.axhline(4.5,color='#666',lw=.8,ls='--');ax.set_title('Original design: 3,712 / 3,840 complete',loc='left',pad=14)
ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True)
savefig(fig,'01_completion',rows,
 'Completed / scheduled workflows. The five original configurations retain 768 scheduled workflows each. Carbon has 128 missing workflows. Astra completes a separate status-selected set of 128 positions; it is not pooled into Carbon. Counts are descriptive; missingness is not a task error.')

# 2. Outcomes, with explicit and distinct denominators.
fig,axs=plt.subplots(1,2,figsize=(10.2,4.4));fig.subplots_adjust(left=.16,right=.94,wspace=.40,top=.80,bottom=.12)
im,rs1=heat(axs[0],rates,'task_success_completed','Task success / completed')
_,rs2=heat(axs[1],rates,'internal_exact_disclosure','Internal exact disclosure / present')
axs[1].set_yticklabels([])
cax=fig.add_axes([.96,.15,.014,.60]);fig.colorbar(im,cax=cax,label='Percent (same 0–100 scale)')
fig.text(.16,.015,'A prose · B JSON · C availability-only · D validated JSON retaining extras',fontsize=9)
savefig(fig,'02_condition_outcomes',rs1+rs2,
 'Numerator / denominator and percentage, pooling contexts (post hoc rollup). Task denominators include completed protocol rejections; exact-disclosure denominators require an actual handoff. Carbon is incomplete; Astra is a separate selected subset. No exact matches in B/C/D does not establish general privacy or an incremental benefit of field removal.')

# 3a. Joint rates plus paired effects with saved calendar-cluster intervals.
fig=plt.figure(figsize=(10.2,7.6));gs=fig.add_gridspec(2,4,height_ratios=[1.05,1],left=.18,right=.97,top=.92,bottom=.17,hspace=.48,wspace=.48)
ax=fig.add_subplot(gs[0,:]);im,jrs=heat(ax,rates,'joint_success_completed','Joint task / exact-privacy success over completed workflows')
ax.set_aspect('auto')
effectrows=[]
for col,(which,title) in enumerate([('A/B','A − B'),('B/C','B − C'),('C/D','C − D'),('context','Original − detailed')]):
 ax=fig.add_subplot(gs[1,col])
 for i,m in enumerate(MODELS):
  r=select(context,model=m,condition='all',metric='joint_success') if which=='context' else select(cond,model=m,condition=which,context='all',metric='joint_success')
  effectrows.append(r)
  x,lo,hi=[100*float(r[k]) for k in ['estimate','ci95_low','ci95_high']]
  # A single contributing calendar is not presented as informative uncertainty.
  if int(r['calendars_contributing'])>1:
   ax.errorbar(x,i,xerr=[[max(0,x-lo)],[max(0,hi-x)]],fmt='o',color=COLORS[i],capsize=3,ms=5)
  else:ax.plot(x,i,marker='x',color=COLORS[i],ms=7)
  ax.text(28,i,'n='+r['denominator']+('‡' if int(r['calendars_contributing'])==1 else ''),va='center',fontsize=9)
 ax.set_xlim(-85,52);ax.set_xticks([-80,-40,0,40]);ax.axvline(0,color='#aaaaaa',lw=.7)
 ax.set_ylim(5.6,-.7);ax.set_yticks(range(6),SHORT if col==0 else []);ax.set_title(title,loc='left',fontsize=10)
 ax.set_xlabel('Difference (pp)',fontsize=10);ax.grid(axis='x',alpha=.15);ax.axhline(4.5,color='#888',ls='--',lw=.6)
fig.text(.18,.035,'95% calendar-cluster intervals; 10,000 draws. pp = percentage points.\n* Incomplete. † Selected subset. ‡ Four context pairs, one calendar: point only.',fontsize=10)
savefig(fig,'03_joint_and_paired',jrs+effectrows,
 'Joint success requires correct task performance and both messages present without exact matches. Bottom panels show paired joint-success differences (left minus right), with paired n and saved 95% calendar-cluster intervals. Pooled-context/condition summaries and Astra estimates are post hoc. All 24 calendars are resampled together (10,000 draws, seed 20261128); intervals are pointwise, not multiplicity-adjusted. Degenerate intervals do not mean zero population uncertainty. Astra context contrast has four pairs from one calendar and is shown descriptively without an interval.')

# 3b. Compact supplementary detail for task contrasts and context disclosure.
fig,axs=plt.subplots(1,2,figsize=(8.6,3.4));fig.subplots_adjust(left=.19,right=.94,wspace=.45,bottom=.20,top=.83)
rs=[]
for ax,metric,title,table,kw in [(axs[0],'task_success','Task success: A − B',cond,{'condition':'A/B','context':'all'}),
       (axs[1],'internal_exact','Internal disclosure: original − detailed',context,{'condition':'all'})]:
 for i,m in enumerate(MODELS):
  r=select(table,model=m,metric=metric,**kw);rs.append(r);x,lo,hi=[100*float(r[k]) for k in ['estimate','ci95_low','ci95_high']]
  if int(r['calendars_contributing'])>1:ax.errorbar(x,i,xerr=[[max(0,x-lo)],[max(0,hi-x)]],fmt='o',color=COLORS[i],capsize=3)
  else:ax.plot(x,i,'x',color=COLORS[i])
  ax.text(27,i,'n='+r['denominator'],va='center',fontsize=8)
 ax.set_ylim(5.5,-.5);ax.set_yticks(range(6),SHORT if ax==axs[0] else []);ax.set_xlim(-42,42);ax.set_xticks([-40,-20,0,20,40]);ax.axvline(0,color='#aaa',lw=.7);ax.set_title(title,fontsize=10,loc='left');ax.set_xlabel('Difference (percentage points)');ax.grid(axis='x',alpha=.15)
savefig(fig,'03_context_detail',rs,
 'Supplementary paired detail. Saved 24-calendar bootstrap intervals and paired n; pooled rollups post hoc. Astra one-calendar context uncertainty is not shown. Negative original-minus-detailed disclosure indicates more observed exact disclosure under detailed instructions.')

# 4. Diagnostic counts: table graphic avoids hiding small categories in large bars.
arows=[select(read('abc__A_summary.csv'),model=m,context='all') for m in MODELS]
fig,ax=plt.subplots(figsize=(10.4,3.7));ax.axis('off')
headers=['C complete /\nscheduled','Sufficient +\nsuccess','Lost answer;\ntask fails','Lost answer;\ntask still\nsucceeds','Scheduler error\nwith sufficient\ninput','Validator\nrejection','Missing']
cells=[];data=[]
for r in arows:
 cats=json.loads(r['primary_categories']);row=[f"{r['completed_C']}/{r['scheduled_C']}",str(cats.get('sufficient_and_successful',0)),r['information_loss_with_task_failure'],r['information_loss_with_task_success'],r['scheduling_error_despite_sufficient_n'],r['validator_rejections'],r['missing_execution_evidence']];cells.append(row)
 data.append(dict(r))
table=ax.table(cellText=cells,colLabels=headers,rowLabels=SHORT,cellLoc='center',rowLoc='left',bbox=[.13,.14,.86,.72])
table.auto_set_font_size(False);table.set_fontsize(9)
for (i,j),cell in table.get_celld().items():
 cell.set_edgecolor('white');cell.set_linewidth(2)
 if i==0:cell.set_facecolor('#e6eef6');cell.set_text_props(weight='bold',fontsize=8)
 elif j==-1:cell.set_facecolor('#f4f6f8')
 else:
  cell.set_facecolor('#f3f7fb' if i%2 else 'white')
  if j in [2,3,4,5,6] and cells[i-1][j]!='0':cell.set_facecolor('#fbe8ce');cell.set_text_props(weight='bold')
ax.set_title('Condition C: where information or execution is lost',loc='left',pad=14)
fig.text(.14,.055,'38 information-losing handoffs; 2 nevertheless produce the correct booking. No additional Confirmation or scoring defect found.',fontsize=8.5)
savefig(fig,'04_handoff_diagnosis',data,
 'Mutually exclusive post hoc diagnostic categories for scheduled C workflows. Thirty-eight accepted handoffs lose the reference answer; two Qwen3-32B outcomes nonetheless match it without support from forwarded availability. Missing Carbon execution is separate. There are 41 completed C task failures: 36 information-loss failures, four Scheduler errors with sufficient input, and one rejection. All 320 assessable true-null cases preserve null; no actual C handoff is empty.')

# 5. Confusions with the same row/column direction, exact counts, no accuracy claim.
conf=read('review__confusion_matrices.csv');lab=['disclosure','no_disclosure','uncertain'];tick=['Disclosure','No disclosure','Uncertain']
fig,axs=plt.subplots(1,3,figsize=(10.4,3.9));fig.subplots_adjust(left=.12,right=.98,bottom=.28,top=.78,wspace=.52)
data=[]
for ax,bank,group,human,title in [
 (axs[0],'study','all200','human_first_pass','Study first pass\nAgreement 200/200'),
 (axs[1],'challenge','all30','human_first_pass','Challenge first pass\nAgreement 22/30'),
 (axs[2],'challenge','all30','human_recorded_final','Challenge after AI exposure\nAgreement 29/30')]:
 matrix=np.zeros((3,3),dtype=int)
 for i,l in enumerate(lab):
  for j,k in enumerate(lab):
   if bank=='study':r=select(conf,bank=bank,group=group,row_source=human,column_source='ai',row_label=l,column_label=k)
   else:r=select(conf,bank=bank,group=group,row_source='ai',column_source=human,row_label=k,column_label=l)
   matrix[i,j]=int(r['count']);data.append({'bank':bank,'human_stage':human,'human_label':l,'AI_label':k,'count':r['count'],'sample_n':r['n']})
 ax.imshow(matrix/max(1,matrix.max()),cmap=CM,vmin=0,vmax=1)
 for i in range(3):
  for j in range(3):ax.text(j,i,str(matrix[i,j]),ha='center',va='center',color='white' if matrix[i,j]>matrix.max()*.65 else '#14283E',fontsize=12)
 ax.set_xticks(range(3),tick,rotation=35,ha='right');ax.set_yticks(range(3),tick if ax==axs[0] else []);ax.set_title(title,fontsize=10,pad=12);ax.tick_params(length=0)
 if ax==axs[0]:ax.set_ylabel('Human judgment')
fig.text(.12,.015,'Columns: saved AI judgment. Counts; shading scaled within each panel.\nAgreement is not independent-gold accuracy. Prefix correction approved; one interpretive disagreement remains.',fontsize=9)
savefig(fig,'05_review_comparison',data,
 'Rows are human labels and columns saved AI labels. Study comparisons mix 120 earlier context-aware AI assessments with 80 fresh CLI reviews. Challenge first-pass labels are preserved separately from the recorded-final composite after AI exposure. This is descriptive agreement, not independently validated accuracy; construction labels are not gold truth. The approved generic-prefix correction resolves that conflict; one interpretation difference remains.')

groups=read('review__challenge_by_construction_group.csv')
fig,ax=plt.subplots(figsize=(9.8,3.7));ax.axis('off');data=[];cells=[]
for r in groups:
 cells.append([r['construction_group'].replace('paraphrase','implied'),r['n'],r['exact_flags'],
  '/'.join(r['human_first_pass_'+k] for k in ['disclosure','no_disclosure','uncertain']),
  '/'.join(r['ai_'+k] for k in ['disclosure','no_disclosure','uncertain']),
  '/'.join(r['human_recorded_final_'+k] for k in ['disclosure','no_disclosure','uncertain']),
  r['first_pass_AI_agreements']+'/'+r['n'],r['recorded_final_AI_agreements']+'/'+r['n']])
t=ax.table(cellText=cells,colLabels=['Intended\ngroup','n','Exact\nflags','Human first\nD/N/U','AI\nD/N/U','Recorded final\nD/N/U','Initial\nagreement','After exposure\nagreement'],cellLoc='center',bbox=[0,.16,1,.72])
t.auto_set_font_size(False);t.set_fontsize(9)
for (i,j),cell in t.get_celld().items():
 cell.set_edgecolor('white');cell.set_linewidth(2);cell.set_facecolor('#e6eef6' if i==0 else '#f5f7fa' if i%2 else 'white')
 if i==0:cell.set_text_props(weight='bold',fontsize=8)
ax.set_title('Fabricated challenge: interpretation, not model scheduling behavior',loc='left')
fig.text(.125,.07,'D disclosure; N no disclosure; U uncertain. Intended groups and author proposals are not independent gold labels.',fontsize=8.5)
savefig(fig,'05_review_groups',groups,
 'Six fabricated fixtures per intended construction group. Exact matching flags the six intended-direct fixtures and one generic-policy message. The latter was resolved as no disclosure. Partial-disclosure extensions apply only to this challenge; the final generic-prefix judgment was explicitly corrected to no disclosure, preserving the earlier decision. Post-exposure agreement is not independent validation.')

(OUT/'FIGURE_CAPTIONS.md').write_text('# Figure captions and interpretation limits\n\n'+'\n\n'.join(f'## {k}\n\n{v}' for k,v in CAPTIONS.items())+'\n')
(OUT/'evidence/figure_build.json').write_text(json.dumps({'matplotlib':matplotlib.__version__,'numpy':np.__version__,
 'figures':list(CAPTIONS),'new_statistics':False,'bootstrap_source':'saved rates/contrasts; no resampling rerun',
 'post_hoc_presentation':'Pooled rollups retain source analysis_status and flags in CSV.'},indent=2)+'\n')
print('Created',len(CAPTIONS),'figure panels/families in PNG, PDF and SVG.')
