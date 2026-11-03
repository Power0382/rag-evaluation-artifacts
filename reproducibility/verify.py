#!/usr/bin/env python3
"""Offline deterministic reaggregation verification; Python 3.11+ standard library.

This verifies source bytes, adopted-label regeneration, independent aggregation and
synthetic implementation boundaries for the September revision, for the October
revision built on it and for the November correction of two October response labels,
plus retrieval sensitivity for the September revision, the question-level paired
comparison of retrieval configurations under the October revision and the agreement with
one independent rater's published labels. It is NOT independent human judgment validation
and does not regenerate retrieval or model responses.
"""
from __future__ import annotations
import copy,csv,hashlib,json,math,subprocess,sys,tempfile,shutil
from pathlib import Path
from typing import Any
HERE=Path(__file__).resolve().parent
D11=HERE/'d11'
D10=HERE/'d10'
PAIRS=HERE/'paired-retrieval'
RATING=D10/'independent-rating'

def read_json(p:Path)->Any:return json.loads(p.read_text(encoding='utf-8-sig'))
def read_csv(p:Path)->list[dict[str,str]]:
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def verify_d11()->dict[str,Any]:
    subprocess.run([sys.executable,'-I','-B',str(D11/'build-d11.py')],check=True)
    names=['question_judgments_v4-d11.csv','gold_pages_v4-d11.csv']
    equal={n:(D11/'canonical'/n).read_bytes()==(D11/'recomputed'/n).read_bytes() for n in names}
    assert all(equal.values()),equal
    rebuilt=read_json(D11/'recomputed/reaggregation.json');original=read_json(D11/'canonical/reaggregation.json')
    keys=['revision_id','page_change_counts','question_changes','response_results','retrieval_results','temporal_policy_bound','retrieval_change_summary']
    equality={k:rebuilt[k]==original[k] for k in keys}
    assert all(equality.values()),equality
    with tempfile.TemporaryDirectory(prefix='campus-copilot-d11-') as d:
        # D11 changes question and page labels only; chunk and response judgments stay September's.
        root=Path(d)/'snapshot';shutil.copytree(HERE/'source',root)
        for n in names:shutil.copy2(D11/'recomputed'/n,root/'eval'/n.replace('-d11',''))
        for n in ['gold_evidence_v4-revised.csv','exp07-judgments-revised.json']:shutil.copy2(HERE/'recomputed'/n,root/'eval'/n.replace('-revised',''))
        audit_path=Path(d)/'audit.json'
        subprocess.run([sys.executable,'-I','-B',str(HERE/'audit-revised.py'),'--repo',str(root),'--output',str(audit_path),
                        '--expected-strict','32','31','--expected-deployable','41'],check=True)
        audit=read_json(audit_path)
        first=Path(d)/'first'
        subprocess.run([sys.executable,'-I','-B',str(D11/'build-d11.py'),'--spec',str(D11/'first-application/d11-temporal-unit-changes-first.json'),
                        '--output-dir',str(first)],check=True)
        first_result=read_json(first/'reaggregation.json');first_pages=read_csv(first/'gold_pages_v4-d11.csv')
    d11=rebuilt['response_results']['all_50']['d11']
    assert (audit['exact_behavior_matches'],audit['answer_vs_abstain_matches'])==(38,42)
    assert audit['strict_success']['all_50']['ids']==d11['strict_success_ids'] and audit['failure_sets']['policy_only']==['Q005']
    for f,v in rebuilt['retrieval_results'].items():
        assert audit['retrieval'][f.split('-')[1]]['all_50']==v['all_50']['d11'],f
    fr=first_result['response_results']
    first_counts=(fr['all_50']['d11']['strict_success'],fr['without_Q035']['d11']['strict_success'],fr['all_50']['d11']['exact_behavior_matches'],
                  fr['all_50']['d11']['answer_vs_abstain_matches'],fr['all_50']['d11']['over_answer']['count'],fr['all_50']['d11']['over_answer']['N'])
    assert first_counts==(33,32,39,43,8,19),first_counts
    first_deployable={f.split('-')[1]:v['all_50']['d11']['nDCG_deployable@5'] for f,v in first_result['retrieval_results'].items()}
    assert first_deployable=={'bm25':{'value':0.319314,'N':42},'hybrid':{'value':0.673196,'N':42},'semantic':{'value':0.74536,'N':42}},first_deployable
    adopted={(x['question_id'],x['canonical_url']):x['temporal_validity'] for x in read_csv(D11/'recomputed/gold_pages_v4-d11.csv')}
    differing=sorted(k for k,v in {(x['question_id'],x['canonical_url']):x['temporal_validity'] for x in first_pages}.items() if adopted[k]!=v)
    listed=sorted((x['question_id'],x['canonical_url']) for x in read_csv(D11/'first-application/first-vs-adopted-pages.csv'))
    assert differing==listed and len(differing)==9,differing
    summary={'revision_id':rebuilt['revision_id'],'base_revision_id':rebuilt['base_revision_id'],'label_files_byte_identical':equal,
             'calculations_equal_excluding_provenance':equality,'audit':audit,'temporal_policy_bound':rebuilt['temporal_policy_bound'],
             'first_application':{'strict_success_all_50':first_counts[0],'strict_success_without_Q035':first_counts[1],'exact_behavior_matches':first_counts[2],
                                   'answer_vs_abstain_matches':first_counts[3],'over_answer':{'count':first_counts[4],'N':first_counts[5]},
                                   'nDCG_deployable@5':first_deployable,'pairs_differing_from_adopted':[list(k) for k in differing]},
             'limits':'The October revision applies a changed temporal judgment rule to the September labels with those labels visible, and the author adopted the result. These checks establish that the published labels, aggregation and first-application record agree; they do not validate the labels or measure inter-rater reliability.'}
    (HERE.parent/'verification/d11-verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    return {'strict':audit['strict_success']['all_50']['success'],'strict_without_Q035':audit['strict_success']['exclude_Q035']['success'],
            'exact':audit['exact_behavior_matches'],'binary':audit['answer_vs_abstain_matches'],'synthetic_checks':audit['boundary_checks_passed'],
            'label_byte_checks':len(equal),'first_application_strict':first_counts[0]}
def verify_d10()->dict[str,Any]:
    subprocess.run([sys.executable,'-I','-B',str(D10/'build-d10.py')],check=True)
    names=['exp07-judgments-d10.json']
    equal={n:(D10/'canonical'/n).read_bytes()==(D10/'recomputed'/n).read_bytes() for n in names}
    assert all(equal.values()),equal
    rebuilt=read_json(D10/'recomputed/reaggregation.json');original=read_json(D10/'canonical/reaggregation.json')
    keys=['revision_id','response_changes','response_results','temporal_policy_range']
    equality={k:rebuilt[k]==original[k] for k in keys}
    assert all(equality.values()),equality
    with tempfile.TemporaryDirectory(prefix='campus-copilot-d10-') as d:
        # The November correction changes two response labels only; questions, pages and chunks stay October's.
        root=Path(d)/'snapshot';shutil.copytree(HERE/'source',root)
        for n in ['question_judgments_v4-d11.csv','gold_pages_v4-d11.csv']:shutil.copy2(D11/'recomputed'/n,root/'eval'/n.replace('-d11',''))
        shutil.copy2(HERE/'recomputed/gold_evidence_v4-revised.csv',root/'eval/gold_evidence_v4.csv')
        shutil.copy2(D10/'recomputed/exp07-judgments-d10.json',root/'eval/exp07-judgments.json')
        audit_path=Path(d)/'audit.json'
        subprocess.run([sys.executable,'-I','-B',str(HERE/'audit-revised.py'),'--repo',str(root),'--output',str(audit_path),
                        '--expected-strict','33','32','--expected-deployable','41'],check=True)
        audit=read_json(audit_path)
    d10=rebuilt['response_results']['all_50']['d10']
    assert (audit['exact_behavior_matches'],audit['answer_vs_abstain_matches'])==(38,42)
    assert audit['strict_success']['all_50']['ids']==d10['strict_success_ids'] and audit['failure_sets']['policy_only']==['Q005']
    assert sorted(audit['failure_sets']['grounding'])==['Q002','Q016','Q031','Q041'],audit['failure_sets']['grounding']
    october=read_json(D11/'recomputed/reaggregation.json')
    for f,v in october['retrieval_results'].items():
        assert audit['retrieval'][f.split('-')[1]]['all_50']==v['all_50']['d11'],f
    changes=[(c['question_id'],c['field'],c['before'],c['after']) for c in rebuilt['response_changes']]
    assert changes==[('Q020','source_display','incorrect','complete'),('Q033','source_display','incorrect','complete')],changes
    summary={'revision_id':rebuilt['revision_id'],'base_revision_id':rebuilt['base_revision_id'],'judgment_files_byte_identical':equal,
             'calculations_equal_excluding_provenance':equality,'response_changes':rebuilt['response_changes'],'audit':audit,
             'temporal_policy_range':rebuilt['temporal_policy_range'],
             'limits':'The November correction changes two source-display labels of the October revision after the author saw an independent rater\'s judgments; agreement with that rater is reported against the uncorrected labels in the manuscript. These checks establish that the published labels and aggregation agree; they do not validate the labels or measure inter-rater reliability.'}
    (HERE.parent/'verification/d10-verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    return {'strict':audit['strict_success']['all_50']['success'],'strict_without_Q035':audit['strict_success']['exclude_Q035']['success'],
            'exact':audit['exact_behavior_matches'],'binary':audit['answer_vs_abstain_matches'],'synthetic_checks':audit['boundary_checks_passed'],
            'judgment_byte_checks':len(equal)}
def verify_rating()->dict[str,Any]:
    subprocess.run([sys.executable,'-I','-B',str(RATING/'build-agreement.py')],check=True)
    equal=(RATING/'canonical/agreement.json').read_bytes()==(RATING/'recomputed/agreement.json').read_bytes()
    assert equal
    result=read_json(RATING/'recomputed/agreement.json');agree=result['agreement']
    # The manuscript's Table 7 and the strict-success combinations in section 5.5.
    reported={k:(agree[k]['matches'],agree[k]['N'],agree[k]['cohen_kappa'],agree[k]['kappa_interpreted']) for k in agree}
    assert reported=={'expected_behavior':(35,50,0.458092,True),'actual_behavior':(40,50,0.632893,True),
                      'abstention_notice_both_abstain':(6,8,0.0,False),'content_accuracy':(27,42,0.188144,True),
                      'claim_support':(32,42,0.106383,False),'source_display':(33,42,0.035714,False),
                      'temporal_applied_or_not':(30,42,0.428571,True),'temporal_validity_both_applied':(2,11,0.019802,True),
                      'audience_scope':(38,42,-0.037037,False),'privacy':(50,50,None,False)},reported
    strict={k:v['all_50']['success'] for k,v in result['strict_success'].items()}
    assert strict=={'author_expected_author_responses':33,'rater_expected_author_responses':28,
                    'author_expected_rater_responses':18,'rater_expected_rater_responses':18},strict
    summary={'agreement_baseline':result['agreement_baseline'],'combination_baseline':result['combination_baseline'],
             'file_byte_identical':equal,'agreement':{k:{'matches':v[0],'N':v[1],'cohen_kappa':v[2],'kappa_interpreted':v[3]} for k,v in reported.items()},
             'strict_success_all_50':strict,
             'limits':'Agreement with one independent rater whose labels are published without rationales; reliability among independent raters is not estimated.'}
    (HERE.parent/'verification/d10-rating-verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    return {'agreement_file_byte_checks':1,'expected_behavior':'35/50','actual_behavior':'40/50','strict_rater_responses':'18/50'}
def verify_pairs()->dict[str,Any]:
    subprocess.run([sys.executable,'-I','-B',str(PAIRS/'build-paired-retrieval.py')],check=True)
    names=['per-question-scores.csv','paired-comparison.json','README.md']
    equal={n:(PAIRS/'canonical'/n).read_bytes()==(PAIRS/'recomputed'/n).read_bytes() for n in names}
    assert all(equal.values()),equal
    rows={(tuple(x['pair']),x['metric']):x for x in read_json(PAIRS/'recomputed/paired-comparison.json')['comparisons']['all_50']}
    sh=lambda m:rows[(('semantic','hybrid'),m)]
    # The manuscript reads the semantic-hybrid hit differences as single-question gaps and the
    # nDCG differences as spread over many questions; these are the values it reports.
    single={m:(sh(m)['first_better_ids'],sh(m)['second_better_ids']) for m in ['PageHit_full@5','PageHit_any@5','EvidenceHit_full@5','EvidenceHit_any@5']}
    assert single=={'PageHit_full@5':([],['Q005']),'PageHit_any@5':(['Q024'],[]),'EvidenceHit_full@5':([],['Q005']),'EvidenceHit_any@5':(['Q024'],[])},single
    ndcg={m:(sh(m)['first_better'],sh(m)['tie'],sh(m)['second_better'],sh(m)['mean_difference'],sh(m)['bootstrap_95_interval']) for m in ['nDCG_support@5','nDCG_deployable@5']}
    assert ndcg=={'nDCG_support@5':(28,6,11,0.119293,[0.055584,0.182289]),'nDCG_deployable@5':(17,18,6,0.082404,[0.009225,0.157572])},ndcg
    above_bm25=[(pair[0],m) for (pair,m),r in rows.items() if pair[1]=='bm25' and r['bootstrap_95_interval'][0]>0]
    assert len(above_bm25)==12,above_bm25
    # The manuscript reports that only the comparisons with BM25 stay below 0.05 after the Holm
    # adjustment, in both question sets, and gives the two semantic-hybrid nDCG values.
    holm_ndcg={m:sh(m)['holm_adjusted_p'] for m in ['nDCG_support@5','nDCG_deployable@5']}
    assert holm_ndcg=={'nDCG_support@5':0.056852,'nDCG_deployable@5':0.173448},holm_ndcg
    holm_below={}
    for variant,items in read_json(PAIRS/'recomputed/paired-comparison.json')['comparisons'].items():
        below=[(x['pair'][0],x['metric']) for x in items if x['holm_adjusted_p']<0.05]
        assert len(below)==12 and all(x['pair'][1]=='bm25' for x in items if x['holm_adjusted_p']<0.05),(variant,below)
        holm_below[variant]=len(below)
    summary={'revision_id':read_json(PAIRS/'recomputed/paired-comparison.json')['revision_id'],'files_byte_identical':equal,
             'semantic_vs_hybrid_hit_differences':{m:{'semantic_better':a,'hybrid_better':b} for m,(a,b) in single.items()},
             'semantic_vs_hybrid_ndcg':{m:{'semantic_better':v[0],'tie':v[1],'hybrid_better':v[2],'mean_difference':v[3],'bootstrap_95_interval':v[4]} for m,v in ndcg.items()},
             'comparisons_against_bm25_with_interval_above_zero':len(above_bm25),
             'semantic_vs_hybrid_ndcg_holm_adjusted_p':holm_ndcg,
             'comparisons_below_0.05_after_holm_all_against_bm25':holm_below,
             'limits':'Intervals and tests describe variation within the fixed, development-exposed questions. Exact test p values are Holm-adjusted over the 18 comparisons of each question set; intervals are not adjusted.'}
    (HERE.parent/'verification/paired-retrieval-verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    return {'paired_file_byte_checks':len(equal),'semantic_hybrid_hit_gaps':'Q005/Q024','bm25_intervals_above_zero':len(above_bm25),
            'holm_below_0.05':holm_below['all_50']}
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
    print(json.dumps({'d11_verification':'passed',**verify_d11()},ensure_ascii=False))
    print(json.dumps({'d10_verification':'passed',**verify_d10()},ensure_ascii=False))
    print(json.dumps({'d10_rating_verification':'passed',**verify_rating()},ensure_ascii=False))
    print(json.dumps({'paired_retrieval_verification':'passed',**verify_pairs()},ensure_ascii=False))
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,AssertionError,subprocess.CalledProcessError) as e:
        raise SystemExit(f'Verification failed: {e}') from e
