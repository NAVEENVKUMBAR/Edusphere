const http = require('http');
const httpProxy = require('http-proxy');

const proxy = httpProxy.createProxyServer({});
const server = http.createServer((req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Authorization, Content-Type');
  
  if (req.method === 'OPTIONS') {
    res.writeHead(200);
    res.end();
    return; 
  }

  if (req.url.startsWith('/api')) {
    proxy.web(req, res, { target: 'http://localhost:5000' });
  } else {
    proxy.web(req, res, { target: 'http://localhost:3000' });
  }
});

server.listen(8080);
console.log('Proxy running on port 8080');
console.log('Frontend: http://localhost:3000 -> :8080');
console.log('Backend: http://localhost:5000/api -> :8080/api');
