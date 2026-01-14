install:
\tpoetry install

project:
\tpoetry run project

build:
\tpoetry build

publish:
\tpoetry publish --dry-run

package-install:
\tpoetry run pip install --force-reinstall dist/*.whl

lint:
\tpoetry run ruff check .

test:
\tpoetry run pytest
