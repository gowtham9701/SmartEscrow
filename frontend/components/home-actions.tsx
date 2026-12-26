'use client';

import Link from 'next/link';
import { useAuth } from '@/lib/auth-context';

export function HomeActions({ placement }: { placement: 'hero' | 'cta' }) {
  const { user, loading } = useAuth();
  const isCta = placement === 'cta';
  const hireHref = user
    ? isCta ? user.role === 'client' ? '/jobs/new' : '/dashboard' : '/talent'
    : '/register?role=client';
  const workHref = user ? '/jobs' : '/register?role=contributor';

  return (
    <div className={isCta ? 'mt-10 flex flex-wrap gap-4' : 'flex flex-wrap gap-3 md:justify-end'}>
      <Link
        href={hireHref}
        aria-disabled={loading}
        onClick={(event) => { if (loading) event.preventDefault(); }}
        className={isCta ? 'btn-ink bg-paper text-coal hover:bg-paper/90' : 'btn-navy'}
      >
        {isCta ? user && user.role !== 'client' ? 'Switch to Employer to Post' : 'Post a Job' : 'Hire Talent'}
      </Link>
      <Link
        href={workHref}
        aria-disabled={loading}
        onClick={(event) => { if (loading) event.preventDefault(); }}
        className={isCta ? 'btn-outline border-paper/40 text-paper hover:bg-paper hover:text-coal' : 'btn-outline'}
      >
        {isCta ? 'Join as Talent' : 'Find Work'}
      </Link>
    </div>
  );
}
