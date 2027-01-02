import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { renderArea } from '../../core/testing.tsx';
import { AddressesPage } from './AddressesPage.tsx';
import { hold, mercy, networks, press, savedList } from './testing.ts';
import { VpnPage } from './VpnPage.tsx';
import { WifiPage } from './WifiPage.tsx';

const disabled = (name: string) => (screen.getByRole('button', { name }) as HTMLButtonElement).disabled;

describe('what the sheets of the network say and offer', () => {
  it('says in a line under the field why a hardware address cannot be right, as vpc-root would refuse it', async () => {
    renderArea(<AddressesPage />, { topics: { net: mercy(), net_saved: savedList() } });
    await press('Change the hardware address of Home');
    fireEvent.click(screen.getByRole('tab', { name: 'Own' }));
    const sheet = within(screen.getByRole('dialog', { name: 'Hardware address' }));
    const typed = (value: string) => fireEvent.change(sheet.getByLabelText(/^Address \(/), { target: { value } });
    for (const [value, why] of [
      ['notes', 'The address has six pairs, as 02:1A:2B:3C:4D:5E.'],
      ['03:1A:2B:3C:4D:5E', 'The second sign of the address is 0, 2, 4, 6, 8, A, C or E.'],
      ['00:00:00:00:00:00', '00:00:00:00:00:00 is no address.'],
    ]) {
      typed(value);
      expect(sheet.getByText(why)).toBeTruthy();
      expect(disabled('Change')).toBe(true);
    }
    typed('02:1a:2b:3c:4d:5e');
    expect(sheet.queryByText(/second sign|six pairs|no address/)).toBeNull();
    expect(disabled('Change')).toBe(false);
  });

  it('has the button for choosing again a VPN file that this device could not read', async () => {
    renderArea(<VpnPage />, { topics: { net: mercy(), net_saved: savedList() } });
    const input = await screen.findByLabelText('VPN file') as HTMLInputElement;
    const chosen = vi.spyOn(input, 'click');
    const file = new File(['[Interface]'], 'office.conf');
    Object.defineProperty(file, 'arrayBuffer', { value: () => Promise.reject(new DOMException('gone', 'NotReadableError')) });
    fireEvent.change(input, { target: { files: [file] } });
    await press('Choose the file again');
    expect(chosen).toHaveBeenCalledTimes(1);
    fireEvent.change(input, { target: { files: [new File(['[Interface]'], 'office.conf')] } });
    await waitFor(() => expect(disabled('Add')).toBe(false));
    expect(screen.queryByRole('button', { name: 'Choose the file again' })).toBeNull();
  });

  it('offers to hide a password that it has shown, in place of showing it again', async () => {
    renderArea(<WifiPage />, {
      act: (id) => (id === 'net.wifi.share' ? { password: 'hunter2-secret', qr: 'WIFI:T:WPA;S:Home;P:hunter2-secret;;' } : true),
      topics: { net: mercy(), wifi: networks, net_saved: savedList() },
    });
    await press(/^Home.*In use/);
    await press('Show password');
    await hold(true);
    await screen.findByText('hunter2-secret');
    expect(screen.queryByRole('button', { name: 'Show password' })).toBeNull();
    await press('Hide the password');
    expect(screen.queryByText('hunter2-secret')).toBeNull();
    expect(screen.getByRole('button', { name: 'Show password' })).toBeTruthy();
  });
});
