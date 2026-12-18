"""Exercise the previous hardened candidate and the updated output in separate roots."""
import copy
import json
import time
from pathlib import Path

from homelab.config import need
from security.custom_images.functional import Functional as CustomTrial
from security.personal_data.functional import Functional as DataTrial
from security.personal_data.policy import SERVICE_KEYS
from security.trixie_updates.build import HEADER, VERSIONS, sha

VERSION_CHECKS = {'different-application-and-node-version','different-application-binary-version'}
PACKAGE_CHECK = 'same-application-new-headers'
OCR_IMAGE = """
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
out = Path('/usr/src/paperless/consume')
image = Image.new('RGB', (1800, 1500), 'white')
draw = ImageDraw.Draw(image)
for n,text in enumerate(('Orchard harvest', 'Fresh orchard apples', 'Orchard garden report')):
    draw.text((160,220+n*200),text,font=ImageFont.load_default(size=76),fill='black')
temp = out/'.synthetic.uploading'
image.save(temp, format='PNG', dpi=(300,300))
temp.chmod(0o644)
temp.rename(out/'scan-fixture.png')
"""
QUERY = """
from documents.models import Document
from django.db.migrations.executor import MigrationExecutor
from django.db import connection
import django, json
e = MigrationExecutor(connection)
ids = list(Document.objects.values_list('id', flat=True))
hits = Document.objects.filter(id__in=ids, id__range=(min(ids),max(ids)),
                                content__icontains='orchard').count()
print(json.dumps(dict(django=django.get_version(),hits=hits,
                      pending=len(e.migration_plan(e.loader.graph.leaf_nodes())))))
"""


def package(runtime, container, phase):
    row = json.loads(runtime.text(['docker','inspect',container]))[0]
    need(row['Image'] == runtime.images[phase], 'Unexpected running image')
    value = runtime.text(['docker','exec',container,'dpkg-query','-W','-f=${Version}',HEADER])
    need(value == VERSIONS[int(phase == 'after')], 'Running header package mismatch')
    return value


class Custom(CustomTrial):
    def passed(self, name):
        # These two profiles update the OS package at a fixed application version.
        if name in VERSION_CHECKS:
            observed = self.details['observed_versions']
            need(observed['before'] == observed['after'], 'Unexpected application upgrade')
            name = PACKAGE_CHECK
        super().passed(name)

    def observe(self, compose, service, phase):
        value = package(self.build, self.identity(compose,service), phase)
        self.details.setdefault('headers',[]).append([phase,value])

    def code_content(self, compose, phase, **kwargs):
        self.observe(compose,'code-server',phase)
        return super().code_content(compose,phase,**kwargs)

    def nc_fixture(self, controller, plan, compose=None):
        phase = 'after' if compose or plan['images']['app'] == self.build.images['after'] else 'before'
        pair = compose or (Path(plan['root'])/'compose.json',controller.project(plan))
        self.observe(pair,'app',phase)
        return super().nc_fixture(controller,plan,compose)


class Personal(DataTrial):
    def upgrade_spec(self, original):
        spec = copy.deepcopy(original)
        roles = self.r.actual
        mapping = SERVICE_KEYS.get(self.name, {k:k for k in spec['services']})
        need(set(mapping) == set(spec['services']), 'Unexpected project services')
        main = 'paperless' if self.name == 'paperless' else 'app'
        for service,role in mapping.items():
            need(spec['services'][service]['image'] == roles['before'][role], 'Baseline image drift')
            if role == main:
                spec['services'][service]['image'] = self.r.images['after']
            else:
                need(roles['before'][role] == roles['after'][role], 'Supporting service changed')
        return spec

    def evidence(self, module, plan, label, **kwargs):
        pair = self.r.pair(module,plan)
        rows = self.r.rows(pair)
        phase = 'before' if label.startswith(('baseline','old-')) else 'after'
        role = 'paperless' if self.name == 'paperless' else 'app'
        container = rows[role]['Id']
        need(rows[role]['Image'] == self.r.images[phase], 'Running application identity drift')
        if self.name != 'paperless':
            self.details.setdefault('headers',[]).append([phase,package(self.r,container,phase)])
            return super().evidence(module,plan,label,**kwargs)
        self.r.mark('paperless-'+label)
        if label in ('baseline-read','candidate-fresh-read'):
            self.execute(container,'python3','-c',OCR_IMAGE)
        deadline = time.monotonic()+300
        while True:
            inventory = module.content_inventory(plan)
            if inventory['documents'] == 2:
                break
            need(time.monotonic()<deadline, 'OCR intake deadline')
            time.sleep(5)
        text = self.execute(container,'python3','manage.py','shell','-c',QUERY)
        result = json.loads(text.strip().splitlines()[-1])
        need(result == dict(django='5.2.19' if phase=='before' else '5.2.20',hits=1,pending=0),
             'OCR content, Django lookup or migration verification failed')
        need(all(d['checksum'] == d['file_sha256'] for d in inventory['rows'])
             and sum(d['content_marker'] for d in inventory['rows']) == 1,
             'Original PDF or image bytes changed')
        self.details.setdefault('documents',[]).append(dict(label=label,phase=phase,**result,
            inventory_sha256=sha(json.dumps(inventory,sort_keys=True).encode())))
        return inventory
