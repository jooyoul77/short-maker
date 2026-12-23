import json,sys,urllib.request
def call(method,params=None,i=1):
    r=urllib.request.Request("http://127.0.0.1:19789/mcp",json.dumps({"jsonrpc":"2.0","id":i,"method":method,"params":params or {}}).encode(),{"Content-Type":"application/json","Accept":"application/json, text/event-stream"})
    return json.loads(urllib.request.urlopen(r,timeout=600).read())
if __name__=="__main__":
    m=sys.argv[1]; p=json.loads(sys.argv[2]) if len(sys.argv)>2 else {}
    print(json.dumps(call(m,p),ensure_ascii=False))
