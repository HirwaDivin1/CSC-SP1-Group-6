"""Launch the B05 core-workflow dashboard and its real local HTTP API.

Only Python standard library is required. The two storage nodes are
separate local directories, NOT independently networked servers.
"""
import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from app import B05Service, Handler

HERE = Path(__file__).resolve().parent


class DashboardHandler(Handler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path in ('/', '/dashboard'):
            payload = (HERE / 'index.html').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(payload)
            return
        if path == '/sample/fictional-report.pdf':
            payload = (HERE / 'sample' / 'fictional-report.pdf').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'application/pdf')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        super().do_GET()


def main():
    parser = argparse.ArgumentParser(description='B05 Finals runnable demo')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--data-dir', type=Path, default=HERE / '.demo-data')
    args = parser.parse_args()
    srv = ThreadingHTTPServer(('127.0.0.1', args.port), DashboardHandler)
    srv.service = B05Service(args.data_dir)
    address = f'http://127.0.0.1:{srv.server_address[1]}'
    print('B05 FINAL DEMONSTRATION', flush=True)
    print(f'Open this link in your browser: {address}', flush=True)
    print('Storage: Node A and Node B are LOCAL folders (simulated outage).', flush=True)
    print('Use the dashboard buttons in order. Press Ctrl+C to stop.', flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.', flush=True)
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
