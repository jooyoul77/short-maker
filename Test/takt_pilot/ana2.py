import json,sys
d=json.load(open(sys.argv[1],encoding='utf8'))
u=d.get('usage',{})
print({k:d.get(k) for k in('num_turns','total_cost_usd','duration_ms','is_error')}, 'out',u.get('output_'+'tok'+'ens'), 'in',u.get('input_'+'tok'+'ens'))
