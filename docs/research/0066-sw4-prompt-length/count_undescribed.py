import json,os,sys,re,collections
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE, os.path.join(HERE,'..','..','..')]
import measure
r=os.path.expanduser('~/lossy-encode/sw4_v11')
probe,shots,routes=measure.build(r)
C=json.load(open(r+'/characters.json'))['characters']
sig={c['display_name']:c['description'][:45] for c in C if c['shots']}
on=collections.defaultdict(set)
for c in C:
    for s in c['shots']: on[s if isinstance(s,int) else s.get('index',s.get('shot'))].add(c['display_name'])
design={c['display_name'] for c in C if c.get('design') and c['shots']}
miss=collections.Counter(); kinds=collections.Counter(); n=0; dm=set(); ex=[]; route=collections.Counter(); over=0
for e in shots:
    i=e['index']; p=' '.join(t for t,_ in measure.clip_prompts(probe,e))
    m=[x for x in on[i] if sig[x] not in p]
    if len(on[i])>2: over+=1
    if m: n+=1; miss.update(m)
    d=[x for x in m if x in design]
    if d: dm.add(i); route[str(getattr(routes.get(i),'route',routes.get(i)))[:40]]+=1; ex.append((i,sorted(on[i]),d))
print('shots',len(shots),'with 3+ cast',over,'cast member undescribed',n,'non-human or masked undescribed',len(dm)); print(miss.most_common()); print(route.most_common(5)); print(ex[:4]); print([x for x in ex if x[0] in(1156,1182,2063)], on[1156],on[1182],on[2063])
