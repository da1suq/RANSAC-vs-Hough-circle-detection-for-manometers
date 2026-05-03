from setuptools import setup, Extension
import pybind11
import sys
import os
 
# принудительно 64-bit на Windows
if sys.platform == 'win32':
    os.environ.setdefault('DISTUTILS_USE_SDK', '1')
    os.environ.setdefault('MSSdk', '1')
 
ext = Extension(
    name='ransac_circle_cpp',
    sources=['ransac_circle.cpp'],
    include_dirs=[pybind11.get_include()],
    language='c++',
    extra_compile_args=(
        ['/std:c++17', '/O2', '/EHsc'] if sys.platform == 'win32'
        else ['-std=c++17', '-O3', '-march=native']
    ),
)
 
setup(
    name='ransac_circle_cpp',
    ext_modules=[ext],
)
 