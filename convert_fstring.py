#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
f-string을 .format()으로 변환하는 스크립트
"""

import re
import sys
import os


def convert_fstring_to_format(line):
    """
    f-string을 .format() 스타일로 변환
    간단한 변환만 지원 (복잡한 표현식은 수동 수정 필요)
    """
    # f"..." 또는 f'...' 패턴 찾기
    pattern = r'f(["\'])((?:(?!\1).)*?)\1'

    def replacer(match):
        quote = match.group(1)
        content = match.group(2)

        # {variable} 패턴 찾기
        # {expression} 형태를 모두 찾음
        var_pattern = r'\{([^}]+)\}'
        variables = re.findall(var_pattern, content)

        # {} 안의 변수들을 순서대로 번호로 치환
        new_content = content
        for i, var in enumerate(variables):
            # 복잡한 표현식은 그대로 유지
            if '.' in var or '[' in var or '(' in var or ':' in var:
                # 포맷 지정자가 있는 경우 (예: {value:.2f})
                if ':' in var:
                    var_name, format_spec = var.split(':', 1)
                    var_name = var_name.strip()
                    new_content = new_content.replace('{' + var + '}', '{' + var_name + ':' + format_spec + '}', 1)
                else:
                    new_content = new_content.replace('{' + var + '}', '{' + var + '}', 1)
            else:
                # 단순 변수는 그대로
                pass

        # .format()에 변수들 추가
        if variables:
            format_args = ', '.join(var.split(':')[0].strip() for var in variables)
            return quote + new_content + quote + '.format(' + format_args + ')'
        else:
            return quote + new_content + quote

    return re.sub(pattern, replacer, line)


def convert_file(input_file, output_file=None):
    """파일의 f-string을 .format()으로 변환"""
    if output_file is None:
        output_file = input_file

    with open(input_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    converted_lines = []
    changes = 0

    for line_num, line in enumerate(lines, 1):
        original = line
        converted = convert_fstring_to_format(line)

        if original != converted:
            changes += 1
            print('Line {}: Changed'.format(line_num))
            print('  Before: {}'.format(original.rstrip()))
            print('  After:  {}'.format(converted.rstrip()))

        converted_lines.append(converted)

    if changes > 0:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.writelines(converted_lines)
        print('\nConverted {} lines in {}'.format(changes, input_file))
    else:
        print('No f-strings found in {}'.format(input_file))

    return changes


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('Usage: python convert_fstring.py <file1> [file2] ...')
        print('   or: python convert_fstring.py --all  (convert all .py files)')
        sys.exit(1)

    if sys.argv[1] == '--all':
        # 모든 Python 파일 변환
        files = []
        for root, dirs, filenames in os.walk('.'):
            # __pycache__ 제외
            dirs[:] = [d for d in dirs if d != '__pycache__']
            for filename in filenames:
                if filename.endswith('.py') and filename != 'convert_fstring.py':
                    files.append(os.path.join(root, filename))

        print('Found {} Python files'.format(len(files)))
        total_changes = 0

        for file in files:
            print('\n' + '='*60)
            print('Processing: {}'.format(file))
            print('='*60)
            changes = convert_file(file)
            total_changes += changes

        print('\n' + '='*60)
        print('Total: {} lines changed in {} files'.format(total_changes, len(files)))
        print('='*60)
    else:
        # 지정된 파일들만 변환
        for file in sys.argv[1:]:
            print('Processing: {}'.format(file))
            convert_file(file)
