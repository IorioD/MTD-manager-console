from flask import Flask, request, jsonify
import subprocess, tempfile, os

app = Flask(__name__)

@app.route('/validate', methods=['POST'])
def validate():
    body = request.get_json() or {}
    rule_yaml = body.get('rule_yaml', '')
    

    if not rule_yaml:
        return jsonify({'valid': False, 'error': 'rule_yaml mancante'}), 400

    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        f.write(rule_yaml)
        tmp_path = f.name

    
    result = subprocess.run(
        ['falco', '-r', '/etc/falco/falco_rules.yaml', '--validate', tmp_path],
        capture_output=True, text=True
    )
    os.unlink(tmp_path)

    if result.returncode == 0:
        return jsonify({'valid': True, 'message': 'Regola valida'})
    else:
        return jsonify({'valid': False, 'error': result.stderr})

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok'})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=9090)
