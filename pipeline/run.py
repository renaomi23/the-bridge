"""Run the whole update: collect -> choose & write -> publish.

GitHub runs this automatically (see .github/workflows/update.yml).
To run it yourself:  python pipeline/run.py
"""
import collect
import editor
import publish

if __name__ == "__main__":
    print("1/3 Collecting new papers")
    collect.collect()
    print("2/3 Choosing and writing today's stories")
    editor.run()
    print("3/3 Publishing site data")
    publish.publish()
