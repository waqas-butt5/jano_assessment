// @vitest-environment jsdom
import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { describe, expect, it } from 'vitest';
import { PageHeading } from '@/components/layout/PageHeading';
import { SectionPanel } from '@/components/layout/SectionPanel';

describe('SectionPanel', () => {
  it('renders a titled panel with panel surface classes', () => {
    render(
      <SectionPanel title="Consent">
        <p>Child</p>
      </SectionPanel>,
    );
    const region = screen.getByRole('region', { name: 'Consent' });
    expect(region).toHaveClass('panel');
    expect(screen.getByText('Child')).toBeInTheDocument();
  });

  it('renders page heading with title utility', () => {
    render(<PageHeading title="New session" description="Nothing is recorded until consent is confirmed." />);
    expect(screen.getByRole('heading', { level: 1, name: 'New session' })).toHaveClass('text-title');
  });
});