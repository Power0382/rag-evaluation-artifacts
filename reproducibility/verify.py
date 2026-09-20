#!/usr/bin/env python3
"""Offline deterministic reaggregation verification; Python 3.11+ standard library.

This verifies source bytes, adopted-label regeneration, independent aggregation,
synthetic implementation boundaries, and sensitivity. It is NOT independent
human judgment validation and does not regenerate retrieval or model responses.
"""
from __future__ import annotations
import copy,csv,hashlib,json,math,subprocess,sys,tempfile,shutil
from pathlib import Path
from typing import Any
HERE=Path(__file__).resolve().parent

def read_json(p:Path)->Any:return json.loads(p.read_text(encoding='utf-8-sig'))
def read_csv(p:Path)->list[dict[str,str]]:
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def main()->None:
    subprocess.run([sys.executable,'-I','-B',str(HERE/'rebuild.py')],check=True)
    names=['question_judgments_v4-revised.csv','gold_pages_v4-revised.csv','gold_evidence_v4-revised.csv','exp07-judgments-revised.json']
    equal={n:(HERE/'canonical'/n).read_bytes()==(HERE/'recomputed'/n).read_bytes() for n in names}
    assert all(equal.values()),equal
    rebuilt=read_json(HERE/'recomputed/reaggregation.json');original=read_json(HERE/'canonical/reaggregation.json')
    equality={k:rebuilt[k]==original[k] for k in ['revision_id','change_counts','response_results','retrieval_results','retrieval_change_summary']}
    assert all(equality.values()),equality
    with tempfile.TemporaryDirectory(prefix='campus-copilot-reaggregation-') as d:
        root=Path(d)/'snapshot';shutil.copytree(HERE/'source',root)
        for n in names:shutil.copy2(HERE/'recomputed'/n,root/'eval'/n.replace('-revised',''))
        audit_path=Path(d)/'audit.json'
        subprocess.run([sys.executable,'-I','-B',str(HERE/'audit-revised.py'),'--repo',str(root),'--output',str(audit_path)],check=True)
        audit=read_json(audit_path)
    sys.path.insert(0,str(HERE/'source'))
    from eval.score_v4 import score_retrieval_rows,load_jsonl,metric_question_sets
    pages=read_csv(HERE/'recomputed/gold_pages_v4-revised.csv');chunks=read_csv(HERE/'recomputed/gold_evidence_v4-revised.csv')
    initial=read_json(HERE/'source/eval/qrel-v4-primary-initial.json')
    # The primary JSON is keyed by the same 424 question-page and 626 question-chunk pairs.
    # Add only serialization/provenance fields from source CSV; keep original first-pass labels.
    basep=read_csv(HERE/'source/eval/gold_pages_v4.csv');basee=read_csv(HERE/'source/eval/gold_evidence_v4.csv')
    pi={(x['question_id'],x['canonical_url']):x for x in initial['pages']}
    ei={(x['question_id'],x['chunk_id']):x for x in initial['evidence']}
    beforep=[dict(x,**pi[(x['question_id'],x['canonical_url'])]) for x in basep]
    beforee=[dict(x,**ei[(x['question_id'],x['chunk_id'])]) for x in basee]
    ids={x['question_id'] for x in pages};sens={};max_initial=0.;max_dup=0.
    for variant,included in [('all_50',ids),('without_Q035',ids-{'Q035'})]:
        sens[variant]={}
        for mode in ['bm25','semantic','hybrid']:
            path=next((HERE/'source/eval/retrieval-frozen-public').glob(f'*{mode}*.jsonl'));rows=load_jsonl(path)
            first=score_retrieval_rows(rows,beforep,beforee,included_question_ids=included)
            final=score_retrieval_rows(rows,pages,chunks,included_question_ids=included)
            sens[variant][mode]={'initial':first,'revised':final}
            if variant=='all_50':
                max_initial=max(max_initial,*[abs(final[m]['value']-first[m]['value']) for m in final])
            else:
                allres=sens['all_50'][mode]['revised'];max_dup=max(max_dup,*[abs(final[m]['value']-allres[m]['value']) for m in final])
        sens[variant]['rankings_unchanged']=all(
            sorted(['bm25','semantic','hybrid'],key=lambda k:sens[variant][k]['initial'][m]['value'])==
            sorted(['bm25','semantic','hybrid'],key=lambda k:sens[variant][k]['revised'][m]['value'])
            for m in sens[variant]['bm25']['revised'])
        assert sens[variant]['rankings_unchanged']
    assert (audit['strict_success']['all_50']['success'],audit['exact_behavior_matches'],audit['answer_vs_abstain_matches'])==(30,36,40)
    assert audit['quality_label_counts']=={k:v for k,v in rebuilt['response_results']['all_50']['revised']['quality_label_counts'].items() if k != 'actual_behavior'}, 'Quality distribution mismatch'
    c=set(audit['failure_sets']['content']);g=set(audit['failure_sets']['grounding']);d=set(audit['failure_sets']['deployment'])
    from collections import Counter
    from urllib.parse import urlsplit
    from eval.score_v4 import top_k_items, normalize_url
    qsets=metric_question_sets(pages,chunks,included_question_ids=ids)
    assert {k:len(v) for k,v in qsets.items()}=={'page_support':45,'page_deployable':39,'text_evidence':38}
    page_full_possible={x['question_id'] for x in pages if x['support_grade']=='full'} & qsets['page_support']
    evidence_full_possible={x['question_id'] for x in chunks if x['evidence_type']=='text_chunk' and x['evidence_grade']=='full'} & qsets['text_evidence']
    assert (len(page_full_possible),len(evidence_full_possible))==(35,28)
    pmap={(x['question_id'],normalize_url(x['canonical_url'])):x for x in pages}
    emap={(x['question_id'],x['chunk_id']):x for x in chunks}
    page_without_chunk={};documents={}
    for mode in ['bm25','semantic','hybrid']:
        path=next((HERE/'source/eval/retrieval-frozen-public').glob(f'*{mode}*.jsonl'))
        found=[]
        for row in load_jsonl(path):
            for x in row['retrieved']:documents[normalize_url(x['url'])]=x
            q=row['id']
            if q not in qsets['text_evidence']:continue
            top=top_k_items(row)
            ph=any(pmap[(q,normalize_url(x['url']))]['support_grade']=='full' for x in top)
            eh=any(emap[(q,str(x['chunk_id']))]['evidence_grade']=='full' and emap[(q,str(x['chunk_id']))]['evidence_type']=='text_chunk' for x in top)
            if ph and not eh:found.append(q)
        page_without_chunk[mode]=sorted(found)
    assert page_without_chunk=={'bm25':['Q003','Q037'],'semantic':[],'hybrid':[]}
    hosts=Counter(urlsplit(u).netloc for u in documents);kinds=Counter(x['page_kind'] for x in documents.values())
    assert (len(documents),len(hosts),hosts['www.honam.ac.kr'])==(237,45,56)
    assert dict(kinds)=={'notice':134,'academic':72,'admission':13,'schedule':12,'contact':4,'certificate':2},dict(kinds)
    case_checks={'metric_denominators':{k:len(v) for k,v in qsets.items()},'full_page_possible_in_page_denominator':len(page_full_possible),'full_text_possible_in_text_denominator':len(evidence_full_possible),'page_full_hit_without_text_full_hit_in_common38':page_without_chunk,'source_distribution':{'unique_documents':len(documents),'unique_hosts':len(hosts),'main_host_documents':hosts['www.honam.ac.kr'],'page_kinds':dict(kinds),'host_document_counts_descending':sorted(hosts.values(),reverse=True)}}
    summary={'revision_id':rebuilt['revision_id'],'canonical_label_files_byte_identical':equal,
             'canonical_calculations_equal_excluding_environment_metadata':equality,
             'audit':audit,'additional_case_checks':case_checks,'initial_vs_revised_retrieval':sens,
             'initial_vs_revised_max_absolute_delta_all50':max_initial,
             'duplicate_exclusion_max_absolute_delta':max_dup,
             'failure_intersections':{'content_grounding':sorted(c&g),'content_deployment':sorted(c&d),'grounding_deployment':sorted(g&d),'all_three':sorted(c&g&d)},
             'environment':{'python':sys.version,'isolated_subprocess':True,'external_python_packages_used':False,'network_database_or_model_calls':False},
             'limits':'Same frozen outputs and accepted human labels. Synthetic checks establish implementation behavior, not human-label validity or inter-rater reliability.'}
    target=HERE.parent/'verification/deterministic-verification.json';target.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'verification':'passed','label_byte_checks':len(equal),'synthetic_checks':audit['boundary_checks_passed'],'strict':30,'exact':36,'binary':40,'initial_sensitivity':max_initial,'dedup_sensitivity':max_dup},ensure_ascii=False))
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,AssertionError,subprocess.CalledProcessError) as e:
        raise SystemExit(f'Verification failed: {e}') from e
