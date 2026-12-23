/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { InitiativeCancelled, InitiativeCompleted, InitiativeInProgress, InitiativePlanned } from "@makeplane/propel/icons";
import type { TInitiativeStatus } from "@plane/types";

type Props = {
  status: TInitiativeStatus;
  className?: string;
};

export function InitiativeStatusIcon({ status, className }: Props) {
  switch (status) {
    case "in-progress":
      return <InitiativeInProgress className={className} />;
    case "completed":
      return <InitiativeCompleted className={className} />;
    case "cancelled":
      return <InitiativeCancelled className={className} />;
    default:
      return <InitiativePlanned className={className} />;
  }
}
