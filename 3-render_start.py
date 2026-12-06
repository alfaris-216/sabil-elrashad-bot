"""تشغيل البوت على استضافة: سيرفر صحة صغير عشان المنصة تفتكره شغال + البوت نفسه."""
import http.server
import os
import socketserver
import threading


def serve_health():
    port = int(os.environ.get('PORT', '8080'))

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'ok'
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with socketserver.TCPServer(('0.0.0.0', port), Handler) as httpd:
        httpd.serve_forever()


if __name__ == '__main__':
    threading.Thread(target=serve_health, daemon=True).start()
    import telegram_approval_bot as bot
    bot.main()
