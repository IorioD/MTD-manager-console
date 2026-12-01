"""
MTD-DEFEDGE Falco Rule Generator API - Versione 4 (CORRETTA)
Aggiunge:
- Database SQLite per tracciare regole generate e errori di validazione
- Endpoint /regenerate per rigenerare una regola con contesto dell'errore
- Endpoint /rules per consultare lo storico delle regole
"""

from flask import Flask, request, jsonify
import pickle, json, yaml, os, sqlite3, uuid
from datetime import datetime
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

app = Flask(__name__)

# =============================================
# 1. CONFIGURAZIONE
# =============================================
MODEL_PATH    = os.environ.get('MODEL_PATH',    '/app/data/falco_tactic_classifier.pkl')
BEHAVIOR_PATH = os.environ.get('BEHAVIOR_PATH', '/app/data/behavior_dataset.json')
DB_PATH       = os.environ.get('DB_PATH',       '/app/data/mtd_rules.db')

print("--- Inizializzazione MTD-DEFEDGE Rule Generator API v4 ---")

with open(MODEL_PATH, 'rb') as f:
    pkg = pickle.load(f)

model     = pkg['model']
le_rule   = pkg['encoders']['rule']
le_prio   = pkg['encoders']['prio']
le_proc   = pkg['encoders']['proc']
le_tactic = pkg['encoders']['tactic']
print(f"[OK] Modello: {pkg['model_name']} | CV F1: {pkg['cv_mean']:.3f}")

with open(BEHAVIOR_PATH, 'r') as f:
    BEHAVIOR_DATASET = json.load(f)
print(f"[OK] Knowledge Base: {len(BEHAVIOR_DATASET)} REC")

# =============================================
# 2. DATABASE SQLite
# =============================================

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS rules (
            rule_id       TEXT PRIMARY KEY,
            rule_name     TEXT,
            rule_yaml     TEXT,
            tactic        TEXT,
            rec_id        TEXT,
            source_type   TEXT,
            confidence    REAL,
            sim_score     REAL,
            stato         TEXT DEFAULT 'pending',
            created_at    TEXT,
            updated_at    TEXT
        );

        CREATE TABLE IF NOT EXISTS validation_errors (
            error_id      TEXT PRIMARY KEY,
            rule_id       TEXT,
            error_message TEXT,
            retry_count   INTEGER DEFAULT 0,
            created_at    TEXT,
            FOREIGN KEY (rule_id) REFERENCES rules(rule_id)
        );
    """)
    conn.commit()
    conn.close()
    print("[OK] Database SQLite inizializzato")

init_db()

def salva_regola(rule_id, rule_name, rule_yaml, tactic, rec_id,
                 source_type, confidence, sim_score):
    now = datetime.utcnow().isoformat()
    conn = get_db()
    conn.execute("""
        INSERT INTO rules (rule_id, rule_name, rule_yaml, tactic, rec_id,
                           source_type, confidence, sim_score, stato,
                           created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
    """, (rule_id, rule_name, rule_yaml, tactic, rec_id,
          source_type, confidence, sim_score, now, now))
    conn.commit()
    conn.close()

def aggiorna_stato_regola(rule_id, stato):
    now = datetime.utcnow().isoformat()
    conn = get_db()
    conn.execute("UPDATE rules SET stato=?, updated_at=? WHERE rule_id=?",
                 (stato, now, rule_id))
    conn.commit()
    conn.close()

def salva_errore(rule_id, error_message):
    error_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    conn = get_db()
    conn.execute("""
        INSERT INTO validation_errors (error_id, rule_id, error_message,
            retry_count, created_at)
        VALUES (?, ?, ?,
            COALESCE((SELECT MAX(retry_count)+1 FROM validation_errors
                      WHERE rule_id=?), 0),
            ?)
    """, (error_id, rule_id, error_message, rule_id, now))
    conn.commit()
    conn.close()
    return error_id

def get_regola(rule_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM rules WHERE rule_id=?", (rule_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

# =============================================
# 3. FUNZIONI DI SUPPORTO ML
# =============================================

def safe_encode(le, value):
    return le.transform([value])[0] if value in le.classes_ else 0

def esegui_rag_gap_analysis(alert_info, predicted_tactic):
    rec_pertinenti = [
        r for r in BEHAVIOR_DATASET
        if r.get('tattica', '').lower() == predicted_tactic.lower()
    ]
    if not rec_pertinenti:
        rec_pertinenti = BEHAVIOR_DATASET

    query = (
        f"{alert_info.get('rule', 'unknown')} "
        f"{alert_info.get('proc_name', '')} "
        f"{alert_info.get('proc_cmdline', '')} "
        f"{alert_info.get('fd_name', '')} "
        f"{alert_info.get('evt_type', '')}"
    )
    corpus_rec = [
        f"{r.get('rec_id','')} {r.get('proc_name','')} "
        f"{r.get('evt_type','')} {r.get('tattica','')} "
        f"{r.get('descrizione','')} {r.get('note','')}"
        for r in rec_pertinenti
    ]
    try:
        vectorizer   = TfidfVectorizer(ngram_range=(1,2), stop_words='english')
        tfidf_matrix = vectorizer.fit_transform(corpus_rec + [query])
        sims         = cosine_similarity(tfidf_matrix[-1], tfidf_matrix[:-1])[0]
        best_idx     = sims.argmax()
        return rec_pertinenti[best_idx], float(sims[best_idx])
    except Exception:
        return (rec_pertinenti[0] if rec_pertinenti else None), 0.0

def formatta_regola_yaml(alert_info, rec, tactic, sim_score, confidence,
                         source_type, validation_error=None):
    proc     = alert_info.get('proc_name', 'unknown')
    ns       = alert_info.get('namespace', 'unknown')
    evt_type = alert_info.get('evt_type', 'openat')
    fd_name  = alert_info.get('fd_name', '')

   
    base_condition = "container.id != host"

    if evt_type in ['openat', 'open'] and fd_name:
        path = '/'.join(fd_name.split('/')[:3])
        base_condition += f' and open_read and fd.name startswith "{path}"'
    elif evt_type in ['execve', 'connect', 'unlinkat']:
        base_condition += f' and evt.type = {evt_type}'
    else:
        base_condition += ' and evt.type = openat'

    if proc not in ['unknown', '']:
        base_condition += f' and proc.name = "{proc}"'
    if ns not in ['unknown', 'default', '']:
        base_condition += f' and k8s.ns.name = "{ns}"'

    
    if validation_error:
        err_lower = validation_error.lower()
        if 'unknown field' in err_lower or 'invalid field' in err_lower:
            # --- MODIFICA ANCHE QUI: Sostituito "container" con la sintassi nativa ---
            base_condition = f'container.id != host and evt.type = {evt_type if evt_type else "openat"}'
            if proc not in ['unknown', '']:
                base_condition += f' and proc.name = "{proc}"'

    if rec:
        rec_id = rec.get('rec_id', 'custom')
        desc = (
            f"Regola MTD Adattiva. Colma il gap {rec_id} ({source_type}). "
            f"Tattica MITRE: {tactic} (Confidenza: {confidence:.1%}). "
            f"Affinita RAG: {sim_score:.2%}."
        )
        if validation_error:
            desc += f" [RIGENERATA dopo errore: {validation_error[:80]}]"
    else:
        rec_id = 'no_rec'
        desc = f"Regola MTD ({source_type}). Tattica: {tactic}."

    yaml_structure = [{
        'rule':      f"MTD Adaptive Protection ({rec_id}_{proc})",
        'desc':      desc,
        'condition': base_condition,
        'output':    (
            f"MTD-DEFEDGE [{tactic.upper()}] "
            "%evt.time proc=%proc.name cmd=%proc.cmdline "
            "ns=%k8s.ns.name container=%container.name"
        ),
        'priority':  'CRITICAL',
        'tags':      ['mtd_defedge', tactic, 'container', 'generated', rec_id]
    }]
    return yaml.dump(yaml_structure, default_flow_style=False, allow_unicode=True)

# =============================================
# 4. ENDPOINT API FLASK
# =============================================

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status':         'ok',
        'model_deployed': pkg['model_name'],
        'cv_f1_score':    round(pkg['cv_mean'], 4),
        'knowledge_base': {
            'total_gap_records': len(BEHAVIOR_DATASET),
            'target_classes':    list(le_tactic.classes_)
        }
    })


@app.route('/predict', methods=['POST'])
def predict():
    """Genera una nuova regola Falco a partire da un alert."""
    try:
        alert = request.get_json()
        if not alert:
            return jsonify({'error': 'Payload JSON richiesto'}), 400

        of           = alert.get('output_fields', {}) or {}
        tags         = alert.get('tags', []) or []
        rule_name    = alert.get('rule', 'unknown')
        tactics_tags = [t.replace('mitre_', '') for t in tags if 'mitre' in t]

        alert_info = {
            'rule':         rule_name,
            'priority':     alert.get('priority', 'Notice'),
            'proc_name':    of.get('proc.name', '')    or 'unknown',
            'proc_cmdline': of.get('proc.cmdline', '') or '',
            'namespace':    of.get('k8s.ns.name', '')  or 'unknown',
            'evt_type':     of.get('evt.type', '')     or '',
            'fd_name':      of.get('fd.name', '')      or '',
            'n_tactics':    len(tactics_tags),
        }

        # Discriminazione PARTIAL vs NONE
        if rule_name in ['unknown', '', 'None', 'NONE_ANOMALY']:
            source_type = "NONE"
            confidence  = 1.0
            cmd_lower   = alert_info['proc_cmdline'].lower()
            fd_lower    = alert_info['fd_name'].lower()
            if 'history' in cmd_lower or '/var/log' in fd_lower:
                tactic = 'defense_evasion'
            elif 'pkexec' in cmd_lower or 'polkit' in cmd_lower:
                tactic = 'privilege_escalation'
            elif '/etc/' in fd_lower or 'shadow' in fd_lower:
                tactic = 'persistence'
            elif 'nc ' in cmd_lower or 'bash -i' in cmd_lower:
                tactic = 'execution'
            else:
                tactic = 'execution'
        else:
            source_type = "PARTIAL"
            feat = [[
                safe_encode(le_rule, alert_info['rule']),
                safe_encode(le_prio, alert_info['priority']),
                safe_encode(le_proc, alert_info['proc_name']),
                alert_info['n_tactics']
            ]]
            probs      = model.predict_proba(feat)[0]
            pred_idx   = probs.argmax()
            tactic     = le_tactic.classes_[pred_idx]
            confidence = float(probs[pred_idx])

        # RAG + generazione regola
        rec, sim_score = esegui_rag_gap_analysis(alert_info, tactic)
        rule_yaml      = formatta_regola_yaml(
            alert_info, rec, tactic, sim_score, confidence, source_type
        )

        # Salva nel database
        rule_id       = str(uuid.uuid4())
        rule_name_gen = (
            f"MTD Adaptive Protection ({rec.get('rec_id','custom')}_"
            f"{alert_info['proc_name']})"
            if rec else f"MTD ({alert_info['proc_name']})"
        )
        salva_regola(rule_id, rule_name_gen, rule_yaml, tactic,
                     rec.get('rec_id') if rec else None,
                     source_type, confidence, sim_score)

        return jsonify({
            'status':           'processed',
            'rule_id':          rule_id,
            'scenario_type':    source_type,
            'alert_received':   alert_info,
            'diagnosis': {
                'predicted_tactic': tactic,
                'confidence':       round(confidence, 4)
            },
            'rag_knowledge_base': {
                'matched_rec_id':      rec.get('rec_id')      if rec else None,
                'rec_description':     rec.get('descrizione') if rec else None,
                'previous_coverage':   rec.get('copertura', 'UNKNOWN') if rec else 'UNKNOWN',
                'semantic_similarity': round(sim_score, 4)
            },
            'generated_rule_yaml': rule_yaml
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/regenerate', methods=['POST'])
def regenerate():
    """
    Rigenera una regola che ha fallito la validazione.
    Non riparte da zero — usa il contesto dell'errore per correggere.
    """
    try:
        body             = request.get_json() or {}
        rule_id          = body.get('rule_id', '')
        validation_error = body.get('validation_error', '')

        if not rule_id:
            return jsonify({'error': 'rule_id richiesto'}), 400

        regola_orig = get_regola(rule_id)
        if not regola_orig:
            return jsonify({'error': f'Regola {rule_id} non trovata'}), 404

        # Salva l'errore e aggiorna lo stato
        salva_errore(rule_id, validation_error)
        aggiorna_stato_regola(rule_id, 'failed')

        # Recupera il REC originale
        rec = next(
            (r for r in BEHAVIOR_DATASET if r.get('rec_id') == regola_orig['rec_id']),
            None
        )

        # Ricostruisce alert_info minimo
        proc_name = regola_orig['rule_name'].split('_')[-1].strip(')')\
                    if '_' in regola_orig['rule_name'] else 'unknown'
        alert_info_min = {
            'rule':         regola_orig['rule_name'],
            'priority':     'Warning',
            'proc_name':    proc_name,
            'proc_cmdline': '',
            'namespace':    'unknown',
            'evt_type':     '',
            'fd_name':      '',
            'n_tactics':    1,
        }

        # Rigenera con contesto dell'errore
        new_rule_yaml = formatta_regola_yaml(
            alert_info_min, rec,
            regola_orig['tactic'],
            regola_orig['sim_score'],
            regola_orig['confidence'],
            regola_orig['source_type'],
            validation_error=validation_error
        )

        # Salva la nuova regola
        new_rule_id = str(uuid.uuid4())
        salva_regola(new_rule_id, regola_orig['rule_name'] + '_retry',
                     new_rule_yaml, regola_orig['tactic'],
                     regola_orig['rec_id'], regola_orig['source_type'],
                     regola_orig['confidence'], regola_orig['sim_score'])

        return jsonify({
            'status':              'regenerated',
            'original_rule_id':    rule_id,
            'new_rule_id':         new_rule_id,
            'validation_error':    validation_error,
            'generated_rule_yaml': new_rule_yaml
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/apply_rule', methods=['POST'])
def apply_rule():
    """Scrive la regola YAML nel file di Falco e aggiorna il DB."""
    try:
        body      = request.get_json() or {}
        rule_yaml = body.get('rule_yaml', '')
        rule_id   = body.get('rule_id', '')

        if not rule_yaml:
            return jsonify({'error': 'Campo rule_yaml richiesto'}), 400

        try:
            yaml.safe_load(rule_yaml)
        except yaml.YAMLError as e:
            return jsonify({'error': f'Sintassi YAML non valida: {str(e)}'}), 400

        local_rules_path = os.environ.get(
            'FALCO_LOCAL_RULES', '/etc/falco/falco_rules.local.yaml'
        )
        with open(local_rules_path, 'a') as f:
            f.write('\n' + rule_yaml)

        if rule_id:
            aggiorna_stato_regola(rule_id, 'applied')

        return jsonify({
            'status':  'applied',
            'rule_id': rule_id,
            'path':    local_rules_path,
            'message': 'Regola MTD iniettata. Falco ricarichera le regole.'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/rules', methods=['GET'])
def get_rules():
    """Storico delle regole generate con il loro stato."""
    try:
        stato = request.args.get('stato', None)
        limit = int(request.args.get('limit', 50))
        conn  = get_db()
        if stato:
            rows = conn.execute(
                "SELECT * FROM rules WHERE stato=? ORDER BY created_at DESC LIMIT ?",
                (stato, limit)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM rules ORDER BY created_at DESC LIMIT ?",
                (limit,)
            ).fetchall()
        conn.close()
        return jsonify({'rules': [dict(r) for r in rows], 'count': len(rows)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=False)
