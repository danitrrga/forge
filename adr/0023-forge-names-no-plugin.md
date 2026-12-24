# forge names no plugin: a plugin describes itself, a project lists it

forge knows nothing about design: a forge plugin carries one small file saying what switching it on means for a project (its skills, the permissions they need, the paragraph a project's instructions get), and a project lists the plugins it uses (`"plugins": ["design"]`); forge writes the project's settings from each listed plugin's file, and the design setting appears only once the design module is installed, never in forge's defaults or examples. Owner, 2026-12-11 (phase 09, D72): "design is not something that comes in the settings of forge by default is something that appears as a setting that comes from installing design module".

Rejected: a design-specific switch with design paths in forge's code.
