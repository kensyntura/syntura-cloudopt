"""CloudOpt Build 8.3.3 Azure billing diagnostics (read-only).

This module compares local cost evidence with diagnostic ActualCost and
AmortizedCost queries. It never marks billing reconciled or promotes savings.
"""
import argparse
import csv
import datetime
import hashlib
import json
import pathlib
import shutil
import subprocess
from decimal import Decimal, InvalidOperation


def run_query(az_executable, url, body):
    command = [
        az_executable, 'rest', '--method', 'post', '--url', url,
        '--body', json.dumps(body), '--output', 'json', '--only-show-errors',
    ]
    try:
        completed = subprocess.run(
            command, capture_output=True, text=True, timeout=120, check=False
        )
        if completed.returncode != 0:
            return {'status': 'ERROR', 'detail': completed.stderr[-600:] or completed.stdout[-600:]}
        response = json.loads(completed.stdout)
        properties = response.get('properties', {})
        return {
            'status': 'RETURNED',
            'columns': properties.get('columns', []),
            'rows': properties.get('rows', [])[:20],
            'nextLink_present': bool(properties.get('nextLink')),
        }
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        return {'status': 'ERROR', 'detail': str(exc)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--csv', required=True)
    parser.add_argument('--subscription', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--reference-total')
    parser.add_argument('--reference-currency')
    args = parser.parse_args()

    source = pathlib.Path(args.csv)
    output = pathlib.Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    result = {
        'build': '8.3.3',
        'subscription_id': args.subscription,
        'source': str(source),
        'status': 'BLOCKED',
        'issues': [],
        'query_diagnostics': {},
        'billing_reconciliation': 'NOT_VERIFIED',
        'financial_promotion': 'BLOCKED',
    }

    rows = []
    if source.exists():
        result['sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
        with source.open(newline='', encoding='utf-8-sig') as handle:
            reader = csv.DictReader(handle)
            result['columns'] = reader.fieldnames
            rows = list(reader)
    else:
        result['issues'].append('SOURCE_CSV_MISSING')

    result['rows'] = len(rows)
    costs = []
    currencies = set()
    days = set()
    invalid = 0
    for row in rows:
        try:
            cost = Decimal(row['cost'])
            if not cost.is_finite():
                raise ValueError('Non-finite cost')
            date_value = None
            for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%m/%d/%y'):
                try:
                    date_value = datetime.datetime.strptime(row['date'], fmt).date()
                    break
                except ValueError:
                    pass
            if date_value is None:
                raise ValueError('Unsupported date')
            costs.append(cost)
            days.add(date_value.isoformat())
            currencies.add(row['currency'])
        except (KeyError, ValueError, ArithmeticError, InvalidOperation, TypeError):
            invalid += 1

    result.update(
        distinct_days=len(days),
        currencies=sorted(currencies),
        invalid_rows=invalid,
        zero_rows=sum(value == 0 for value in costs),
        csv_total=str(sum(costs)) if costs else None,
    )
    if invalid:
        result['issues'].append('INVALID_SOURCE_ROWS')
    if len(currencies) != 1:
        result['issues'].append('CURRENCY_NOT_UNIQUE')
    if costs and all(value == 0 for value in costs):
        result['issues'].append('ALL_ZERO_COST_UNVERIFIED')

    if args.live:
        if not days:
            result['issues'].append('LIVE_QUERY_NO_DATES')
        else:
            az_executable = shutil.which('az.cmd') or shutil.which('az.exe') or shutil.which('az')
            if not az_executable:
                for kind in ('ActualCost', 'AmortizedCost'):
                    result['query_diagnostics'][kind] = {
                        'status': 'ERROR', 'detail': 'AZURE_CLI_EXECUTABLE_NOT_FOUND'
                    }
                    result['issues'].append(kind.upper() + '_QUERY_FAILED')
            else:
                start = min(days)
                end = (datetime.date.fromisoformat(max(days)) + datetime.timedelta(days=1)).isoformat()
                scope = '/subscriptions/' + args.subscription
                url = (
                    'https://management.azure.com' + scope
                    + '/providers/Microsoft.CostManagement/query?api-version=2023-03-01'
                )
                for kind in ('ActualCost', 'AmortizedCost'):
                    body = {
                        'type': kind,
                        'timeframe': 'Custom',
                        'timePeriod': {
                            'from': start + 'T00:00:00Z',
                            'to': end + 'T00:00:00Z',
                        },
                        'dataset': {
                            'granularity': 'None',
                            'aggregation': {
                                'totalCost': {'name': 'Cost', 'function': 'Sum'}
                            },
                        },
                    }
                    diagnostic = run_query(az_executable, url, body)
                    result['query_diagnostics'][kind] = diagnostic
                    if diagnostic['status'] != 'RETURNED':
                        result['issues'].append(kind.upper() + '_QUERY_FAILED')
                    elif diagnostic['nextLink_present']:
                        result['issues'].append('QUERY_PAGINATION_NOT_RECONCILED')
    else:
        result['issues'].append('LIVE_QUERY_NOT_PERFORMED')

    if args.reference_total is not None:
        try:
            reference = Decimal(args.reference_total)
            if not reference.is_finite():
                raise InvalidOperation('Non-finite reference')
            result['reference_total'] = str(reference)
            if args.reference_currency != next(iter(currencies), None):
                result['issues'].append('REFERENCE_CURRENCY_MISMATCH')
            elif costs and not invalid:
                result['comparison_delta'] = str(sum(costs) - reference)
                result['billing_reconciliation'] = 'REFERENCE_COMPARISON_ONLY'
        except (InvalidOperation, ValueError):
            result['issues'].append('INVALID_REFERENCE_TOTAL')
    else:
        result['issues'].append('AUTHORITATIVE_BILLING_TOTAL_MISSING')

    result['issues'] = list(dict.fromkeys(result['issues']))
    (output / 'latest.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print('CLOUDOPT FINOPS BUILD 8.3.3 GENERATED')
    print('STATUS: BLOCKED')
    print('ROWS:', len(rows))
    print('ZERO ROWS:', result['zero_rows'])
    print('ISSUES:', ','.join(result['issues']))
    print('FINANCIAL PROMOTION: BLOCKED')
    print('OUTPUT:', output / 'latest.json')


if __name__ == '__main__':
    main()
