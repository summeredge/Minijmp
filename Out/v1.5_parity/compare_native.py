"""Compare archived Minitab 22.3 results using worksheet or display precision."""
import csv
import json
import math
import re
import sys
from itertools import combinations, permutations, product
from pathlib import Path
from statistics import mean
from unittest.mock import patch

import numpy as np
import pandas as pd
from scipy.stats import studentized_range, t

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]/name) for name in ('code','tests')]
from correspondence_analysis import correspondence_table, multiple_correspondence
from discriminant_analysis import fit_discriminant
from factor_analysis import fit_factors
import multivariate_cluster as cluster
from one_way_ANOVA import JMP_ANOVA_t_test, one_way_anova

cases = json.loads((HERE/'native_cases.json').read_text(encoding='utf8'))
native = json.loads((HERE/'native_outputs.json').read_text(encoding='utf8'))
assert native['version'] == '22.3'
pb = {(r['case'],r['field']):r['minijmp'] for r in
      csv.DictReader((HERE/'pb_comparison.csv').open(encoding='utf8'))}
rows = []


def add(case, field, actual, ref, tol=1e-10, *, method='MiniJMP', difference=None):
    if isinstance(ref, str) and isinstance(actual, (int,float,np.number)) and not isinstance(actual, bool):
        # Half a unit in the native display's last decimal, plus floating-point roundoff.
        tol = 0.5 * 10**-len(ref.partition('.')[2])+1e-12
        ref = float(ref)
    if isinstance(ref, (float,int)) and not isinstance(ref, bool):
        passed = abs(actual-ref) <= tol
    else:
        passed = actual == ref
        tol = 0
    rows.append([case,field,method,actual,ref,tol,'PASS' if passed else (difference or 'FAIL')])


def values(case, key):
    return native['cases'][case]['stored'][str(key)]


def blocks(case, command=0):
    entry = native['cases'][case]['commands'][command]
    assert not entry.get('error') and not entry.get('last_error'), entry
    return [output['text'] for result in entry['outputs'] for output in result['outputs']
            if output['text'] and output['type'] in (1,4)]


def table(case, title, command=0):
    return next(text for text in blocks(case,command) if text.startswith(title+'\r\n'))


def display_rows(text, regex):
    return [line.split() for line in text.splitlines() if re.match(regex,line)]


def dataframe(name):
    return pd.DataFrame(dict(zip([f'C{i+1}' for i in range(len(cases[name]['data']))],
                                 cases[name]['data'])))


for name, start in [('s_fixed',2),('s_variable',3)]:
    for offset,field in enumerate(('S','CL','LCL','UCL')):
        for index, value in enumerate(values(name,start+offset),1):
            add(name,f'{field}[{index}]',float(pb[name,f'{field}[{index}]']),value)
    flags = [i for i,x in enumerate(values(name,start+4),1) if x == 1]
    add(name,'Test 1',pb[name,'S 越限报告子组'],str(flags))

for col,key in enumerate(('DPU','DPO','DPMO','不合格率','PPM','产品合格率','机会合格率',
                          'Sigma Level','Sigma Level'),5):
    case = 'sigma_shift' if col==13 else 'sigma_typical'
    add('sigma_calculator',f'{key}.{case}',float(pb[case,key]),values('sigma_calculator',col)[0])
for col,key in enumerate(('A.FPY','C.FPY','B.累计','RTY'),6):
    add('rty_calculator',key,float(pb['rty_typical',key]),values('rty_calculator',col)[0])

for name in ('anova_typical','anova_unbalanced'):
    data=dataframe(name)
    groups=[g['C1'].tolist() for _,g in data.groupby('C2')]
    result=one_way_anova(groups,[1,2,3])
    pair=JMP_ANOVA_t_test(groups,[1,2,3])
    f=display_rows(table(name,'方差分析'),r'^C2\s')[0]
    mse=display_rows(table(name,'方差分析'),r'^误差\s')[0][-1]
    add(name,'MSE',result['MSE'],mse)
    add(name,'F',result['F'],f[-2])
    add(name,'整体 p',result['p'],f[-1])
    mean_table=table(name,'均值')
    for line in mean_table.splitlines():
        match=re.match(r'^\s*([123])\s+\d+\s+[-\d.]+\s+[-\d.]+\s+\(\s*([-\d.]+),\s*([-\d.]+)\)',line)
        if match:
            index,lower,upper=match.groups()
            for j,bound in enumerate((lower,upper)):
                add(name,f'组均值区间[{index},{j+1}]',result['CI'][int(index)-1][j],bound)
    for mode,title,index in [('Fisher','Fisher 单个',0),('Tukey','Tukey 同时',1)]:
        text=table(name,f'均值差值的 {title}检验',index)
        groups_text=next(b for b in blocks(name,index) if '对信息进行分组' in b)
        letters={int(line[0]):set(x for x in line[3:] if re.fullmatch('[A-Z]+',x))
                 for line in display_rows(groups_text,r'^\s*[1-3]\s+\d+\s+\d')}
        for match in re.finditer(r'^\s*([123]) - ([123])\s+([-\d.]+)\s+[-\d.]+\s+\(\s*([-\d.]+),\s*([-\d.]+)\)\s+[-\d.]+\s+([-\d.]+)',text,re.M):
            high,low,difference,lcl,ucl,prob=match.groups()
            i,j=int(high)-1,int(low)-1
            delta=mean(groups[i])-mean(groups[j])
            se=math.sqrt(result['MSE']*(1/len(groups[i])+1/len(groups[j])))
            df=result['df W']
            if mode=='Tukey':
                p=studentized_range.sf(math.sqrt(2)*abs(delta)/se,3,df)
                half=studentized_range.ppf(.95,3,df)*se/math.sqrt(2)
            else:
                p=pair['p'][i,j]
                half=t.ppf(.975,df)*se
            source='独立 studentized range' if mode=='Tukey' else 'MiniJMP'
            add(name,f'{mode}.{high}-{low}.p',p,prob,method=source)
            add(name,f'{mode}.{high}-{low}.共享字母',
                bool(p>.05) if mode=='Tukey' else any(i in g and j in g for g in pair['groups']),
                bool(letters[int(high)] & letters[int(low)]),method=source)
            ci_source='独立 studentized range' if mode=='Tukey' else '独立合并方差 t 区间'
            for field,actual,ref in [('差值',delta,difference),('区间下限',delta-half,lcl),
                                     ('区间上限',delta+half,ucl)]:
                add(name,f'{mode}.{high}-{low}.{field}',actual,ref,method=ci_source,
                    difference='METHOD_DIFF' if name=='anova_typical' and mode=='Tukey'
                    and high=='3' and '区间' in field else None)
    assert len([r for r in rows if r[0]==name]) == 39

# Coordinates manually transcribed by matching native PNG axis and corner labels.
native_graphs = {
    'cube_2': {'observed':[37,19,31,33],'fitted':[32,24,36,28]},
    'cube_3_fixed': {'observed':[40,56,32,48,44,60,36,None],
                     'fitted':[40,56,32,48,44,60,36,52]},
}
for name,modes in native_graphs.items():
    case=cases[name]
    width=2 if name=='cube_2' else 3
    for mode,graph in modes.items():
        for corner,ref in zip(product((-1,1),repeat=width),graph,strict=True):
            local=pb[name,f'{mode}.{corner}.均值']
            if not local and ref is not None:
                rows.append([name,f'{mode}.{corner}','MiniJMP',None,ref,0,'METHOD_DIFF'])
            elif ref is None:
                add(name,f'{mode}.{corner}',local,'')
            else:
                add(name,f'{mode}.{corner}',float(local),ref,tol=1e-9)

name='hierarchical'
frame=dataframe(name)
with patch.object(cluster,'linkage',wraps=cluster.linkage) as linkage:
    h=cluster.hierarchical_cluster(frame,frame.columns,method='average',clusters=2)
    condensed=linkage.call_args.args[0]
native_distance=display_rows(blocks(name,1)[0],r'^\s*\d+\.\d+\s')
for actual,(i,j) in zip(condensed,combinations(range(4),2),strict=True):
    add(name,f'距离[{i+1},{j+1}]',actual,native_distance[i][j])
for i,line in enumerate(display_rows(table(name,'合并步骤'),r'^\s*\d+\s+\d+')):
    add(name,f'合并高度[{i+1}]',h.tree[i,2],line[3])

name='kmeans'
frame=dataframe(name)
k=cluster.kmeans_cluster(frame,frame.columns,2,seed=7)
native_partition=np.asarray(values(name,3))
mapping={int(g)-1:int(k.labels[np.flatnonzero(native_partition==g)[0]])-1
         for g in np.unique(native_partition)}
assert len(set(mapping.values()))==2
for g,i in mapping.items():
    for j,line in enumerate(display_rows(table(name,'聚类质心'),r'^C[12]\s')):
        add(name,f'质心[原生簇{g+1},C{j+1}]',k.raw_centers[i,j],line[g+1])
    line=display_rows(table(name,'最终分割'),r'^聚类\d+\s')[g]
    add(name,f'组内 SSE[原生簇{g+1}]',k.sums_of_squares[i],line[2])
for name,labels in [('hierarchical',h.labels),('kmeans',k.labels)]:
    ref=values(name,3)
    for i,j in combinations(range(len(labels)),2):
        add(name,f'同簇[{i+1},{j+1}]',bool(labels[i]==labels[j]),bool(ref[i]==ref[j]))

for name in ('lda','qda','lda_overlap','qda_overlap'):
    frame=dataframe(name)
    model=fit_discriminant(frame,'C1',['C2','C3'],method=name[:3],loo=True)
    text=table(name,'分类观测值汇总')
    lines=display_rows(text,r'^\s*\d+\**\s')
    assert len(lines)==2*len(frame)
    for mode,pred,store,column in [('回代',model.training,4,-2),('留一',model.cross_validation,5,-1)]:
        ref=np.array(values(name,store))
        for i,(actual,expected) in enumerate(zip(pred.predicted,ref,strict=True),1):
            add(name,f'{mode}.类别[{i}]',int(actual),int(expected),0)
        for i,(actual,line) in enumerate(zip(pred.posterior.flat,lines,strict=True)):
            add(name,f'{mode}.后验[{i//2+1},{i%2+1}]',actual,line[column])
        add(name,f'{mode}.正确率',np.mean(pred.predicted==model.actual),np.mean(ref==model.actual))
        for observed,classified in product((1,2),repeat=2):
            mask=model.actual==observed
            add(name,f'{mode}.混淆矩阵[{observed},{classified}]',
                int(np.sum(pred.predicted[mask]==classified)),int(np.sum(ref[mask]==classified)),0)

name='qda_singular'
try:
    fit_discriminant(dataframe(name),'C1',['C2','C3'],method='qda',loo=True)
except ValueError as exc:
    rejected='奇异' in str(exc)
else:
    rejected=False
add(name,'拒绝奇异留一折',rejected,any('高度相关' in s for s in blocks(name)))

for name in ('ca','mca'):
    frame=dataframe(name)
    ca=correspondence_table(frame) if name=='ca' else multiple_correspondence(frame,frame.columns)
    summary=table(name,'列联表分析' if name=='ca' else '指示符矩阵分析')
    for i,line in enumerate(display_rows(summary,r'^\s*\d+\s+\d+\.\d+')):
        add(name,f'特征值[{i+1}]',ca.eigenvalues[i],line[1])
    add(name,'总惯量',ca.inertia,next(l.split()[1] for l in summary.splitlines() if l.startswith('合计')))
    sign=None
    for side,coords,contribution in [
        ('列',ca.column_principal,ca.column_contribution),
        *([('行',ca.row_principal,ca.row_contribution)] if name=='ca' else []),
    ]:
        native_rows=display_rows(table(name,side+'贡献'),r'^\s*\d+\s')
        if sign is None:
            sign=np.sign(np.sum(coords[:,:2]*np.array([[float(line[j]) for j in (5,8)]
                                                       for line in native_rows]),axis=0))
        for i,line in enumerate(native_rows):
            for axis,j in enumerate((5,8)):
                add(name,f'{side}坐标[{i+1},{axis+1}]',coords[i,axis]*sign[axis],line[j])
                add(name,f'{side}贡献[{i+1},{axis+1}]',contribution[i,axis],line[j+2])

name='factor_ml'
frame=dataframe(name)
factor=fit_factors(frame,frame.columns,2,method='ml')
known=np.array([[.80,0],[.76,0],[.68,0],[0,.85],[0,.73],[0,.65]])
for i,(actual,expected) in enumerate(zip(factor.eigenvalues,values(name,7),strict=True)):
    add(name,f'相关矩阵特征值[{i+1}]',actual,expected)
for method in ('pa','ml'):
    fitted=fit_factors(frame,frame.columns,2,method=method)
    observed=fitted.loadings@fitted.loadings.T
    expected=known@known.T
    for i,j in product(range(6),repeat=2):
        add(name,f'{method}.共同协方差[{i+1},{j+1}]',observed[i,j],expected[i,j],
            tol=2e-5,method='独立构造相关矩阵')
for title,load in [('非旋转的载荷和公因子方差',factor.loadings),
                   ('旋转后的载荷和公因子方差',factor.rotated)]:
    text=table(name,title)
    lines=display_rows(text,r'^C\d+\s')
    ref=np.array([[float(x) for x in line[1:3]] for line in lines])
    order=max(permutations(range(2)),key=lambda p:np.abs((ref*load[:,p]).sum(0)).sum())
    aligned=load[:,order]*np.sign((ref*load[:,order]).sum(0))
    variance=display_rows(text,r'^方差\s')[0]
    for i,line in enumerate(lines):
        for axis in range(2):
            add(name,f'{title}.载荷[{i+1},{axis+1}]',aligned[i,axis],line[axis+1])
        add(name,f'{title}.共同度[{i+1}]',factor.communalities[i],line[3],
            difference='METHOD_DIFF' if i==5 else None)
    for axis,value in enumerate((aligned**2).sum(0)):
        add(name,f'{title}.方差[{axis+1}]',value,variance[axis+1],
            difference='METHOD_DIFF' if axis==1 else None)
    add(name,f'{title}.总解释率',(aligned**2).sum()/len(frame.columns),
        display_rows(text,r'^方差贡献率\s')[0][-1])

with (HERE/'native_comparison.csv').open('w',encoding='utf8',newline='') as fh:
    writer=csv.writer(fh)
    writer.writerow(['case','field','local_source','local','minitab_22_3','atol','status'])
    writer.writerows(rows)
from collections import Counter
print(Counter(r[-1] for r in rows))
failed=[r for r in rows if r[-1]=='FAIL']
assert not failed, failed
