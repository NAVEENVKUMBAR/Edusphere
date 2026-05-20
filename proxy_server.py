from flask import Flask, request, Response
import requests

app = Flask(__name__, static_folder='frontend', static_url_path='')

@app.route('/')
def index():
    return app.send_static_file('index.html')

@app.route('/<path:path>', methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'])
def static_proxy(path):
    if path.startswith('api/'):
        url = f'http://localhost:5000/{path}'
        print(f'[PROXY] {request.method} {path} -> {url}')
        try:
            if request.method == 'OPTIONS': 
                response = Response('', 200)
                response.headers['Access-Control-Allow-Origin'] = '*'
                response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
                response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
                return response
            
            resp = requests.request(
                method=request.method,
                url=url,
                headers={k: v for k, v in request.headers if k.lower() not in ['host', 'connection']},
                data=request.get_data(),
                cookies=request.cookies,
                allow_redirects=False,
                timeout=30
            )
            print(f'[PROXY] Backend response: {resp.status_code}')
            excluded_headers = ['content-encoding', 'content-length', 'transfer-encoding', 'connection']
            headers = [(k, v) for k, v in resp.headers.items() if k.lower() not in excluded_headers]
            response = Response(resp.content, resp.status_code, headers)
            response.headers['Access-Control-Allow-Origin'] = '*'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
            return response
        except requests.exceptions.RequestException as e:
            print(f'[PROXY ERROR] {e}')
            return Response(f'Backend unavailable: {str(e)}', 502)
    try:
        return app.send_static_file(path)
    except:
        return Response('Not found', 404)

@app.route('/api/<path:path>', methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'])
def api_proxy(path):
    url = f'http://localhost:5000/api/{path}'
    print(f'[PROXY] {request.method} /api/{path} -> {url}')
    try:
        if request.method == 'OPTIONS':
            response = Response('', 200)
            response.headers['Access-Control-Allow-Origin'] = '*'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'
            return response
        
        resp = requests.request(
            method=request.method,
            url=url,
            headers={k: v for k, v in request.headers if k.lower() not in ['host', 'connection']},
            data=request.get_data(),
            cookies=request.cookies,
            allow_redirects=False,
            timeout=30
        )
        print(f'[PROXY] Backend response: {resp.status_code}')
        excluded_headers = ['content-encoding', 'content-length', 'transfer-encoding', 'connection']
        headers = [(k, v) for k, v in resp.headers.items() if k.lower() not in excluded_headers]
        response = Response(resp.content, resp.status_code, headers)
        response.headers['Access-Control-Allow-Origin'] = '*'
        return response
    except requests.exceptions.RequestException as e:
        print(f'[PROXY ERROR] {e}')
        return Response(f'Backend unavailable: {str(e)}', 502)

if __name__ == '__main__':
    print('\n🚀 Proxy Server Running on port 8080')
    print('   Frontend + Backend combined')
    print('   Run: ngrok http 8080\n')
    app.run(host='0.0.0.0', port=8080, debug=False)
