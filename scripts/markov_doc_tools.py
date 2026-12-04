"""Small shared docs generator for the three additive simulation slices."""
from dataclasses import is_dataclass
from pathlib import Path
import json
from pydantic import TypeAdapter


def generate(root,folder,models,check=False):
    out=root/'docs/contracts'/folder;files={};md=[f'# {folder} contracts (generated)','',
        'Generated from source. Synthetic assessment only; never execution authority.','']
    for model in models:
        md += [f'## {model.__name__}','']
        if hasattr(model,'model_fields'):
            md += ['| Field | Required | Meaning |','| --- | --- | --- |']
            for name,field in model.model_fields.items():
                if not field.description:raise ValueError(f'undocumented application field {model.__name__}.{name}')
                desc=field.description.replace('|','/')
                md += [f'| `{name}` | {field.is_required()} | {desc} |']
            schema=model.model_json_schema()
        else:
            md += ['Pure frozen domain dataclass. Semantics are defined in the design page.']
            schema=TypeAdapter(model).json_schema()
        files[f'{model.__name__}.schema.json']=json.dumps(schema,sort_keys=True,indent=2)+'\n'
        md += ['',f'[Schema]({model.__name__}.schema.json)','']
    files['REFERENCE.md']='\n'.join(md)
    stale=[]
    for rel,text in files.items():
        p=out/rel
        if check:
            if not p.exists() or p.read_text()!=text:stale.append(rel)
        else:p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
    extra=[p.name for p in out.glob('*') if p.is_file() and p.name not in files]
    if check and (stale or extra):
        print(json.dumps({'stale':stale,'orphan':extra}));return 1
    print(f'{folder}: {len(files)} generated documents {"checked" if check else "written"}')
    return 0
