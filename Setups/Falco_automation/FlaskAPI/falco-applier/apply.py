from flask import Flask, request, jsonify
import os
import subprocess

app = Flask(__name__)


RULES_PATH = "/etc/falco/falco_rules.local.yaml"

@app.route('/apply', methods=['POST'])
def apply_rule():
    data = request.get_json()
    if not data or 'rule_yaml' not in data:
        return jsonify({"status": "error", "message": "Campo rule_yaml richiesto"}), 400

    rule_content = data['rule_yaml']

    try:
        # 1. Scrittura del file di configurazione di Falco
        with open(RULES_PATH, 'w') as f:
            f.write(rule_content)
        
        
        pid = subprocess.check_output(["pidof", "falco"]).decode().strip()
        os.kill(int(pid), 1) # 1 = SIGHUP

        return jsonify({
            "status": "applied",
            "message": "Regola MTD iniettata con successo. Falco ricaricato.",
            "path": RULES_PATH
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001) # Gira sulla porta 5001 per non fare conflitto
